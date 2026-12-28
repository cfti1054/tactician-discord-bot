import { DiscordSDK } from '@discord/embedded-app-sdk';

// Discord hosts the iframe on <application ID>.discordsays.com.
// The server uses its own application ID and verifies the OAuth identity.
export async function enterIsland() {
  const clientId = /^(\d+)\.discordsays\.com$/.exec(location.hostname)?.[1];
  if (!clientId) throw new Error('Discord activity origin required');
  const sdk = new DiscordSDK(clientId, {disableConsoleLogOverride: true});
  await sdk.ready();
  if (!sdk.guildId) throw new Error('Guild required');
  const { code } = await sdk.commands.authorize({
    client_id: clientId,
    response_type: 'code',
    prompt: 'none',
    state: '',
    scope: ['identify'],
  });
  const response = await fetch('/api/v1/island/activity', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({code, guild_id: sdk.guildId}),
    cache: 'no-store',
    signal: AbortSignal.timeout(15000),
  });
  if (!response.ok) throw new Error('Island authentication failed');
  const {access_token, token} = await response.json();
  const auth = await sdk.commands.authenticate({access_token});
  if (!auth || auth.user.id !== token.split('.')[1]) throw new Error('Invalid user');
  return token;
}
