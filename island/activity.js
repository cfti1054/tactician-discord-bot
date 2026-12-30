import { Common, DiscordSDK, Events } from '@discord/embedded-app-sdk';

// Only return fixed messages and numeric codes. SDK errors can contain OAuth data.
class EntryError extends Error {
  constructor(stage, hint, code) {
    super(hint);
    this.notice = `[${stage}${Number.isInteger(code) ? ' ' + code : ''}] ${hint}`;
  }
}

async function step(stage, hint, run, timeout = 15000) {
  let timer;
  try {
    const expired = new Promise((_, reject) => {
      timer = setTimeout(() => reject(new EntryError(stage, '응답 시간이 초과됐어요. 다시 시도해 주세요.')), timeout);
    });
    return await Promise.race([run(), expired]);
  } catch (error) {
    if (error instanceof EntryError) throw error;
    if (stage === '승인' && /redirect[_ -]?uri/i.test(error?.message || '')) {
      throw new EntryError(stage, '관리자가 Discord 개발자 포털에서 OAuth2 Redirects 설정을 확인해야 해요.', error.code);
    }
    throw new EntryError(stage, hint, error?.code);
  } finally {
    clearTimeout(timer);
  }
}

// Discord hosts the iframe on <application ID>.discordsays.com.
// The server uses its own application ID and verifies the OAuth identity.
export async function enterIsland(onPictureInPicture) {
  const clientId = /^(\d+)\.discordsays\.com$/.exec(location.hostname)?.[1];
  if (!clientId) throw new EntryError('앱 주소', '디스코드 서버의 활동 메뉴에서 열어 주세요.');
  const sdk = await step('SDK 연결', '디스코드와 연결할 수 없어요. 활동을 다시 열어 주세요.', async () => {
    const client = new DiscordSDK(clientId, {disableConsoleLogOverride: true});
    await client.ready();
    return client;
  });
  if (!sdk.guildId) throw new EntryError('서버', '서버 채널에서 아일랜드를 실행해 주세요.');
  const { code } = await step('승인', '디스코드 계정 승인을 완료하지 못했어요.', () => sdk.commands.authorize({
    client_id: clientId,
    response_type: 'code',
    prompt: 'none',
    state: '',
    scope: ['identify'],
  }), 120000);
  const response = await step('요청', '아일랜드 인증 서버에 연결할 수 없어요.', () => fetch('/api/v1/island/activity', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({code, guild_id: sdk.guildId}),
    cache: 'no-store',
    signal: AbortSignal.timeout(15000),
  }));
  if (!response.ok) {
    const hints = {
      401: '디스코드 인증이 거절됐어요. 앱 설정과 인증 정보를 확인해 주세요.',
      403: '서버 가입 상태와 아일랜드 이용 역할을 확인해 주세요.',
      404: '아일랜드 인증 경로를 찾지 못했어요. 웹과 봇의 배포 버전을 확인해 주세요.',
      502: '봇 또는 디스코드 API에 연결하지 못했어요.',
      503: '봇이 준비 중이거나 아일랜드 설정이 누락됐어요.',
    };
    throw new EntryError('서버 인증', hints[response.status] || '입장 요청을 처리하지 못했어요.', response.status);
  }
  const {access_token, token} = await step('서버 응답', '인증 응답을 읽을 수 없어요.', () => response.json());
  const auth = await step('계정 연결', '디스코드 계정 연결이 거절됐어요.', () => sdk.commands.authenticate({access_token}));
  if (!auth?.user?.id || auth.user.id !== token?.split('.')[1]) {
    throw new EntryError('계정 확인', '접속 계정이 일치하지 않아요. 활동을 다시 열어 주세요.');
  }
  // The viewport covers initial layout and clients without this event.
  // Enter the island even if the host rejects or never answers SUBSCRIBE.
  if (onPictureInPicture) {
    sdk.subscribe(Events.ACTIVITY_LAYOUT_MODE_UPDATE, ({layout_mode}) => {
      onPictureInPicture(layout_mode === Common.LayoutModeTypeObject.PIP);
    }).catch(() => {});
  }
  return token;
}
