from __future__ import annotations

from typing import Optional

from discord.ext import commands

from site_accounts.config import load_config
from site_accounts.cog import SiteAccounts
from site_accounts.store import SiteAccountStore


async def setup_site_accounts(bot: commands.Bot, guild_id: Optional[str] = None) -> None:
    """설정이 다 있을 때만 켠다. 설정이 없거나 잘못돼도 봇의 다른 기능은 그대로 뜬다."""
    config, reason = load_config(guild_id)
    if config is None:
        print(f"사이트 계정 모듈 꺼짐 : {reason}")
        return
    await bot.add_cog(SiteAccounts(bot, config, SiteAccountStore(config.db_dsn)))
