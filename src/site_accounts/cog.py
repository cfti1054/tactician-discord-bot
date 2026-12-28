"""사이트 계정 발급: 역할 감지, 안내 패널, 본인에게만 보이는 ID/PW.

사이트는 /api/v1/site-accounts로 발급 목록을 읽기만 하고, 봇은 사이트를 호출하지 않는다.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Optional, Tuple

import discord
from discord import app_commands
from discord.ext import commands, tasks

from site_accounts.config import SiteAccountConfig
from site_accounts.passwords import generate_password, hash_password
from site_accounts.store import DB_ERRORS, MemberSnapshot, SiteAccount, SiteAccountStore

CONFIRM_TIMEOUT = 120.0
RESYNC_MINUTES = 10
MSG_NO_ROLE = "서버 역할이 하나 이상 있어야 계정이 발급돼요. 서버 관리자에게 확인해 주세요."
MSG_ERROR = "지금 계정 정보를 확인할 수 없어요. 잠시 후 다시 시도해 주세요."
MSG_PASSWORD_CHANGED = (
    "다른 요청에서 PW가 먼저 바뀌어 이 요청은 취소했어요. 가장 최근에 표시된 PW를 사용하고, "
    "모르겠다면 아래 버튼으로 다시 재발급해 주세요."
)
MSG_OLD_PANEL = "예전 안내 메시지예요. 채널에 고정된 최신 안내의 버튼을 눌러 주세요."
NO_MENTIONS = discord.AllowedMentions.none()


def snapshot(member: discord.Member) -> MemberSnapshot:
    """역할이 하나라도 있으면(@everyone 제외) 발급 대상이다."""
    role_ids = tuple(sorted(str(role.id) for role in member.roles if not role.is_default()))
    return MemberSnapshot(
        discord_id=member.id,
        username=member.name,
        display_name=member.display_name,
        avatar_url=str(member.display_avatar.url),
        role_ids=role_ids,
        eligible=bool(role_ids),
    )


def panel_embed() -> discord.Embed:
    embed = discord.Embed(
        title="먼종별 계정 안내",
        description="서버 역할을 하나 이상 받은 뒤 아래 버튼에서 내 계정을 확인하세요.",
        color=discord.Color.dark_teal(),
    )
    embed.set_footer(text="응답은 버튼을 누른 사람에게만 표시됩니다.")
    return embed


def account_embed(
    account: SiteAccount, site_url: str, password: Optional[str] = None, *, reissued: bool = False
) -> discord.Embed:
    if password and reissued:
        description = "PW를 재발급했어요. PW는 지금 한 번만 표시되니 꼭 저장해 주세요."
    elif password:
        description = "계정이 발급됐어요. PW는 지금 한 번만 표시되니 꼭 저장해 주세요."
    else:
        description = "이미 발급된 계정이에요. PW를 잊었다면 [비밀번호 재발급]을 눌러 주세요."
    name = discord.utils.escape_markdown(account.display_name)
    embed = discord.Embed(
        title=f"{name}님의 사이트 계정", description=description, color=discord.Color.dark_teal()
    )
    embed.add_field(name="상태", value="발급완료", inline=False)
    embed.add_field(name="ID", value=f"```\n{account.login_id}\n```", inline=False)
    if password:
        embed.add_field(name="PW", value=f"```\n{password}\n```", inline=False)
    embed.add_field(name="사이트", value=site_url, inline=False)
    return embed


class PanelView(discord.ui.View):
    """채널에 고정하는 공용 안내의 버튼 (봇 재시작 후에도 동작)."""

    def __init__(self, cog: "SiteAccounts") -> None:
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(
        label="내 계정 확인", style=discord.ButtonStyle.success, custom_id="site_account:show"
    )
    async def show(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self.cog.show_account(interaction)


class AccountView(discord.ui.View):
    """본인 안내에 붙는 버튼 (봇 재시작 후에도 동작)."""

    def __init__(self, cog: "SiteAccounts") -> None:
        super().__init__(timeout=None)
        self.cog = cog
        self.add_item(discord.ui.Button(label="사이트 열기", url=cog.config.site_url))

    @discord.ui.button(
        label="비밀번호 재발급",
        style=discord.ButtonStyle.secondary,
        custom_id="site_account:reset_password",
    )
    async def reset(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self.cog.ask_reissue(interaction)


class ReissueConfirmView(discord.ui.View):
    """본인 안내의 버튼 자리에 잠시 표시하는 확인 단계.

    version은 확인 단계를 열 때의 PW 버전. 그사이 PW가 바뀌었으면 재발급하지 않는다.
    """

    def __init__(
        self, cog: "SiteAccounts", version: Optional[datetime], opened_by: discord.Interaction
    ) -> None:
        super().__init__(timeout=CONFIRM_TIMEOUT)
        self.cog = cog
        self.version = version
        self.opened_by = opened_by

    async def on_timeout(self) -> None:
        # 눌러도 반응 없는 버튼이 남지 않게 원래 안내로 되돌린다
        try:
            await self.opened_by.edit_original_response(content=None, view=AccountView(self.cog))
        except discord.HTTPException:
            pass

    @discord.ui.button(label="재발급", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.is_finished():  # 연달아 누른 두 번째 클릭
            await interaction.response.defer()
            return
        self.stop()
        await self.cog.reissue(interaction, self.version)

    @discord.ui.button(label="취소", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.stop()
        await interaction.response.edit_message(content=None, view=AccountView(self.cog))


class SiteAccounts(commands.Cog):
    def __init__(self, bot: commands.Bot, config: SiteAccountConfig, store: SiteAccountStore) -> None:
        self.bot = bot
        self.config = config
        self.store = store
        # 멤버 상태를 읽고 저장하는 순서를 지켜, 전체 동기화가 더 최신 이벤트를 덮어쓰지 않게 한다
        self._sync_lock = asyncio.Lock()
        self._panel_lock = asyncio.Lock()
        # 해시 하나가 64MB를 쓰므로 동시에 두 개까지만 계산한다
        self._hash_slots = asyncio.Semaphore(2)

    async def cog_load(self) -> None:
        self.bot.add_view(PanelView(self))
        self.bot.add_view(AccountView(self))
        print("사이트 계정 모듈 로드 완료")

    async def cog_unload(self) -> None:
        self.resync.cancel()
        await self.store.close()

    # ------------------------------------------------------------------ 역할 감지
    @commands.Cog.listener()
    async def on_ready(self) -> None:
        # 다시 연결됐을 때도 바로 한 번 맞춘다
        if self.resync.is_running():
            self.resync.restart()
        else:
            self.resync.start()

    @tasks.loop(minutes=RESYNC_MINUTES)
    async def resync(self) -> None:
        """DB 장애 등으로 놓친 발급·회수를 주기적으로 다시 맞춘다."""
        await self.sync_guild()

    async def sync_guild(self) -> None:
        """기존 멤버 발급과, 꺼져 있던 동안 바뀐 역할·퇴장 반영. 여러 번 실행해도 결과가 같다."""
        guild = self.bot.get_guild(self.config.guild_id)
        if guild is None:
            print(f"사이트 계정 : 서버를 찾지 못했습니다 (guild_id={self.config.guild_id})")
            return
        try:
            if not guild.chunked:
                await guild.chunk()
            async with self._sync_lock:
                members = [snapshot(m) for m in guild.members if not m.bot]
                issued, revoked = await self.store.sync_all(guild.id, members)
        except Exception as exc:
            print(f"사이트 계정 동기화 실패 : {type(exc).__name__}")
            return
        if issued or revoked or self.resync.current_loop == 0:
            print(f"사이트 계정 동기화 완료 : 새로 발급 {issued}명, 퇴장 반영 {revoked}명")

    async def _current_member(self, user_id: int) -> Optional[discord.Member]:
        """봇이 아는 가장 최신 멤버 정보. 서버에 없으면 None.

        멤버 캐시는 역할 변경 이벤트가 전달되기 전에 갱신된다. 버튼의 interaction.user는
        클릭 당시의 복사본이라, 처리 중에 회수된 역할이 남아 있을 수 있어 권한 확인에 쓰지 않는다.
        """
        guild = self.bot.get_guild(self.config.guild_id)
        if guild is None:
            raise RuntimeError("서버 정보를 아직 불러오지 못했습니다.")
        member = guild.get_member(user_id)
        if member is None and not guild.chunked:
            try:
                member = await guild.fetch_member(user_id)
            except discord.NotFound:
                return None
        return member

    async def _sync_current(self, user_id: int) -> Optional[SiteAccount]:
        """최신 멤버 상태를 DB에 맞춘다. 지금 쓸 수 있는 계정이 있을 때만 돌려준다."""
        async with self._sync_lock:
            member = await self._current_member(user_id)
            if member is None:
                await self.store.revoke(self.config.guild_id, [user_id])
                return None
            account, created = await self.store.sync_member(self.config.guild_id, snapshot(member))
        if created and account is not None:
            print(f"사이트 계정 발급완료 : {account.account_key}")
        return account if account is not None and account.eligible else None

    async def _sync_event(self, member: discord.Member) -> None:
        if member.bot or member.guild.id != self.config.guild_id:
            return
        try:
            await self._sync_current(member.id)
        except Exception as exc:
            # 주기 동기화나 버튼 클릭 때 다시 맞춘다
            print(f"사이트 계정 저장 실패 : {type(exc).__name__}")

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        if (
            before.roles != after.roles
            or before.display_name != after.display_name
            or before.display_avatar != after.display_avatar
        ):
            await self._sync_event(after)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        await self._sync_event(member)

    @commands.Cog.listener()
    async def on_raw_member_remove(self, payload: discord.RawMemberRemoveEvent) -> None:
        if payload.guild_id != self.config.guild_id:
            return
        try:
            async with self._sync_lock:
                await self.store.revoke(payload.guild_id, [payload.user.id])
        except Exception as exc:
            print(f"사이트 계정 퇴장 반영 실패 : {type(exc).__name__}")

    # ------------------------------------------------------------------ 본인 안내
    def _from_guild(self, interaction: discord.Interaction) -> bool:
        return interaction.guild_id == self.config.guild_id

    async def _new_password(
        self, user_id: int, version: Optional[datetime]
    ) -> Tuple[str, Optional[datetime]]:
        """새 PW와 저장된 버전. 해시만 저장하며, 저장하지 못했으면 버전이 None."""
        password = generate_password()
        async with self._hash_slots:
            password_hash = await asyncio.to_thread(hash_password, password)
        saved = await self.store.set_password(self.config.guild_id, user_id, password_hash, version)
        return password, saved

    async def _recheck(self, user_id: int) -> Optional[SiteAccount]:
        """안내를 표시하기 직전의 계정. 처리하는 동안 자격을 잃었으면 None."""
        account = await self.store.get(self.config.guild_id, user_id)
        member = await self._current_member(user_id)
        if account is None or not account.eligible:
            return None
        if member is None or not snapshot(member).eligible:
            return None
        return account

    async def _reply(
        self,
        interaction: discord.Interaction,
        content: Optional[str],
        embed: Optional[discord.Embed] = None,
        view: Optional[discord.ui.View] = None,
    ) -> None:
        """본인 안내를 고친다. embed에 MISSING을 주면 표시 중인 ID/PW를 그대로 둔다."""
        await interaction.edit_original_response(
            content=content, embed=embed, view=view, allowed_mentions=NO_MENTIONS
        )

    async def show_account(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        user_id = interaction.user.id
        embed = view = None
        try:
            panel = await self.store.get_panel(self.config.guild_id)
            clicked = (interaction.channel_id, interaction.message.id if interaction.message else None)
            if not self._from_guild(interaction) or panel != clicked:
                content: Optional[str] = MSG_OLD_PANEL
            else:
                password = saved = None
                account = await self._sync_current(user_id)
                if account is not None:
                    if account.password_hash is None:
                        password, saved = await self._new_password(user_id, None)
                    account = await self._recheck(user_id)
                if account is None:
                    content = MSG_NO_ROLE
                else:
                    # 저장하지 못했거나 그 뒤에 또 바뀐 PW는 쓸 수 없으므로 보여 주지 않는다
                    valid = saved is not None and saved == account.password_updated_at
                    content = None
                    embed = account_embed(account, self.config.site_url, password if valid else None)
                    view = AccountView(self)
        except Exception as exc:
            print(f"사이트 계정 안내 실패 : {type(exc).__name__}")
            content, embed, view = MSG_ERROR, None, None
        await self._reply(interaction, content, embed, view)

    async def ask_reissue(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()  # 새 메시지 없이 버튼이 달린 안내를 고친다
        embed = discord.utils.MISSING
        view: Optional[discord.ui.View] = None
        try:
            account = await self._recheck(interaction.user.id) if self._from_guild(interaction) else None
            if account is None:
                content, embed = MSG_NO_ROLE, None
            else:
                content = "재발급하면 기존 PW는 더 이상 쓸 수 없어요. 재발급할까요?"
                view = ReissueConfirmView(self, account.password_updated_at, interaction)
        except Exception as exc:
            print(f"사이트 계정 재발급 확인 실패 : {type(exc).__name__}")
            content, view = MSG_ERROR, AccountView(self)
        await self._reply(interaction, content, embed, view)

    async def reissue(self, interaction: discord.Interaction, version: Optional[datetime]) -> None:
        await interaction.response.edit_message(content="새 PW를 만들고 있어요…", view=None)
        user_id = interaction.user.id
        embed = view = None
        try:
            password = saved = None
            account = await self._sync_current(user_id) if self._from_guild(interaction) else None
            if account is not None:
                if account.password_updated_at == version:
                    password, saved = await self._new_password(user_id, version)
                account = await self._recheck(user_id)
            if account is None:
                content: Optional[str] = MSG_NO_ROLE
            elif saved is None or saved != account.password_updated_at:
                content = MSG_PASSWORD_CHANGED
                embed = account_embed(account, self.config.site_url)
                view = AccountView(self)
            else:
                content = None
                embed = account_embed(account, self.config.site_url, password, reissued=True)
                view = AccountView(self)
                print(f"사이트 계정 PW 재발급 : {account.account_key}")
        except Exception as exc:
            print(f"사이트 계정 PW 재발급 실패 : {type(exc).__name__}")
            # 저장된 뒤에 난 오류일 수 있어, 이미 바뀌었을지 모르는 PW는 지우고 다시 시도할 버튼만 남긴다
            content, embed, view = MSG_ERROR, None, AccountView(self)
        await self._reply(interaction, content, embed, view)

    # ------------------------------------------------------------------ 안내 패널
    @app_commands.command(name="계정발급채널", description="멤버가 사이트 계정을 확인할 채널을 등록하고 안내 메시지를 올립니다.")
    @app_commands.rename(channel="채널")
    @app_commands.describe(channel="안내 메시지를 올릴 채널 (다른 채널을 고르면 옮겨집니다)")
    @app_commands.default_permissions(manage_guild=True)
    async def set_channel(self, interaction: discord.Interaction, channel: discord.TextChannel) -> None:
        guild = interaction.guild
        if guild is None or guild.id != self.config.guild_id:
            await interaction.response.send_message("❌ 이 서버에서는 사용할 수 없습니다.", ephemeral=True)
            return
        if not interaction.permissions.manage_guild:
            await interaction.response.send_message("❌ 서버 관리 권한이 필요합니다.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        try:
            async with self._panel_lock:
                message = await self._publish_panel(guild, channel)
        except DB_ERRORS as exc:
            print(f"사이트 계정 안내 패널 저장 실패 : {type(exc).__name__}")
            await interaction.followup.send("❌ 계정 DB에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.", ephemeral=True)
            return
        except discord.HTTPException as exc:
            await interaction.followup.send(
                f"❌ {channel.mention}에 안내를 올리지 못했습니다. 봇의 채널 보기·메시지 보내기·"
                f"메시지 기록 보기·링크 첨부 권한을 확인해 주세요.\n`{exc}`",
                ephemeral=True,
            )
            return

        note = ""
        if not message.pinned:
            try:
                await message.pin(reason="사이트 계정 안내")
            except discord.HTTPException:
                note = "\n📌 메시지를 고정하지 못했습니다. 필요하면 직접 고정해 주세요."
        await interaction.followup.send(f"✅ 계정 발급 채널을 {channel.mention}(으)로 등록했습니다: {message.jump_url}{note}", ephemeral=True)

    async def _publish_panel(self, guild: discord.Guild, channel: discord.TextChannel) -> discord.Message:
        """저장된 안내가 있으면 고치고, 지워졌거나 채널이 바뀌었으면 새로 올린다."""
        saved = await self.store.get_panel(guild.id)
        if saved is not None and saved[0] == channel.id:
            try:
                message = await channel.fetch_message(saved[1])
                return await message.edit(embed=panel_embed(), view=PanelView(self))
            except discord.NotFound:
                pass
        message = await channel.send(embed=panel_embed(), view=PanelView(self))
        try:
            await self.store.set_panel(guild.id, channel.id, message.id)
        except Exception:
            if not await self._panel_saved(guild.id, channel.id, message.id):
                # 남겨 두면 다시 실행할 때 안내가 두 개가 된다
                await self._delete_panel(channel, message.id)
                raise
        if saved is not None and saved[0] != channel.id:
            old_channel = guild.get_channel(saved[0])
            if isinstance(old_channel, discord.TextChannel):
                await self._delete_panel(old_channel, saved[1])
        return message

    async def _panel_saved(self, guild_id: int, channel_id: int, message_id: int) -> bool:
        """저장 중 오류가 났어도(응답만 끊긴 경우 등) 실제로는 저장됐는지 확인한다."""
        try:
            return await self.store.get_panel(guild_id) == (channel_id, message_id)
        except Exception:
            # 확인할 수 없으면 저장 안 된 것으로 본다. 저장됐더라도 다음 실행 때 지워진 메시지를 새로 올린다
            return False

    async def _delete_panel(self, channel: discord.TextChannel, message_id: int) -> None:
        try:
            await channel.get_partial_message(message_id).delete()
        except discord.NotFound:
            pass
        except Exception as exc:
            print(
                f"사이트 계정 안내 메시지 정리 실패 : {type(exc).__name__}"
                f" (channel_id={channel.id}, message_id={message_id}) 직접 지워 주세요."
            )
