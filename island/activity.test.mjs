import assert from 'node:assert/strict';
import {test} from 'node:test';

test('Discord SDK handshake, guild login and authentication', async () => {
  const origin = 'https://discord.com';
  const location = {
    hostname: '123.discordsays.com',
    origin: 'https://123.discordsays.com',
    search: '?frame_id=f&instance_id=i&platform=desktop&guild_id=456',
  };
  const calls = [];
  let approvalError;
  let layoutError;
  let status = 200;
  let receive;
  function reply(payload) {
    queueMicrotask(() => receive({origin, data:[1, payload]}));
  }
  function postMessage([opcode, message]) {
    if (opcode === 0) {
      assert.equal(message.client_id, '123');
      reply({cmd:'DISPATCH', evt:'READY', nonce:null, data:{
        v:1, config:{api_endpoint:'api', environment:'test'},
      }});
      return;
    }
    const {cmd, nonce, args} = message;
    calls.push(cmd);
    if (cmd === 'AUTHORIZE') {
      assert.equal(args.prompt, 'none');
      assert.deepEqual(args.scope, ['identify']);
      if (approvalError) {
        reply({cmd, nonce, evt:'ERROR', data:approvalError});
        return;
      }
      reply({cmd, nonce, evt:null, data:{code:'example'}});
    } else if (cmd === 'AUTHENTICATE') {
      assert.equal(args.access_token, 'mock');
      reply({cmd, nonce, evt:null, data:{
        access_token:'mock', scopes:['identify'], expires:'later',
        user:{id:'789', username:'tester', discriminator:'0', public_flags:0},
        application:{id:'123', name:'island', description:''},
      }});
    } else if (cmd === 'SUBSCRIBE') {
      assert.equal(message.evt, 'ACTIVITY_LAYOUT_MODE_UPDATE');
      if (layoutError) reply({cmd, nonce, evt:'ERROR', data:layoutError});
      else reply({cmd, nonce, evt:null, data:{evt:message.evt}});
    }
  }
  globalThis.location = location;
  globalThis.document = {referrer: origin};
  globalThis.window = {
    location, parent: {postMessage},
    addEventListener(type, fn) { if (type === 'message') receive = fn; },
  };
  globalThis.fetch = async (path, request) => {
    calls.push('POST');
    assert.equal(path, '/api/v1/island/activity');
    assert.deepEqual(JSON.parse(request.body), {code:'example', guild_id:'456'});
    if (status !== 200) return new Response('private upstream details', {status});
    return Response.json({access_token:'mock', token:'456.789.0.signature'});
  };
  const {enterIsland} = await import('./static/discord-activity.js');
  assert.equal(await enterIsland(), '456.789.0.signature');
  assert.deepEqual(calls, ['AUTHORIZE', 'POST', 'AUTHENTICATE']);

  calls.length = 0;
  const layouts = [];
  assert.equal(await enterIsland(pip => layouts.push(pip)), '456.789.0.signature');
  assert.deepEqual(calls, ['AUTHORIZE', 'POST', 'AUTHENTICATE', 'SUBSCRIBE']);
  for (const layout_mode of [1, 0, 1, 2]) {
    reply({cmd:'DISPATCH', evt:'ACTIVITY_LAYOUT_MODE_UPDATE', nonce:null, data:{layout_mode}});
  }
  await Promise.resolve();
  assert.deepEqual(layouts, [true, false, true, false]);

  calls.length = 0;
  layoutError = {code:4000, message:'Unsupported event'};
  assert.equal(await enterIsland(pip => layouts.push(pip)), '456.789.0.signature');
  assert.deepEqual(calls, ['AUTHORIZE', 'POST', 'AUTHENTICATE', 'SUBSCRIBE']);
  assert.equal(layouts.length, 4);

  calls.length = 0;
  approvalError = {code:4000, message:'Invalid redirect_uri: private auth details'};
  await assert.rejects(enterIsland(), error =>
    error.notice.includes('[승인 4000]') && error.notice.includes('Redirects') && !error.notice.includes('private'));
  assert.deepEqual(calls, ['AUTHORIZE']);

  calls.length = 0;
  approvalError = undefined;
  status = 502;
  await assert.rejects(enterIsland(), error =>
    error.notice.includes('[서버 인증 502]') && !error.notice.includes('private'));
  assert.deepEqual(calls, ['AUTHORIZE', 'POST']);
});
