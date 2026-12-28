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
      assert.deepEqual(args.scope, ['identify']);
      reply({cmd, nonce, evt:null, data:{code:'example'}});
    } else if (cmd === 'AUTHENTICATE') {
      assert.equal(args.access_token, 'mock');
      reply({cmd, nonce, evt:null, data:{
        access_token:'mock', scopes:['identify'], expires:'later',
        user:{id:'789', username:'tester', discriminator:'0', public_flags:0},
        application:{id:'123', name:'island', description:''},
      }});
    }
  }
  globalThis.location = location;
  globalThis.document = {referrer: origin};
  globalThis.window = {
    location, parent: {postMessage},
    addEventListener(type, fn) { if (type === 'message') receive = fn; },
  };
  globalThis.fetch = async (path, request) => {
    assert.equal(path, '/api/v1/island/activity');
    assert.deepEqual(JSON.parse(request.body), {code:'example', guild_id:'456'});
    return Response.json({access_token:'mock', token:'456.789.0.signature'});
  };
  const {enterIsland} = await import('./static/discord-activity.js');
  assert.equal(await enterIsland(), '456.789.0.signature');
  assert.deepEqual(calls, ['AUTHORIZE', 'AUTHENTICATE']);
});
