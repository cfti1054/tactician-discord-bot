"""디스코드 활동의 기본 실행 명령을 유지하면서 전역 명령어를 동기화한다."""

import discord
from discord.ext import commands


async def sync_global_commands(bot: commands.Bot) -> int:
    try:
        return len(await bot.tree.sync())
    except discord.HTTPException as exc:
        # discord.py 2.7의 CommandTree에는 Discord가 만든 PRIMARY_ENTRY_POINT가 없다.
        # 서버가 이 명령의 누락을 거부한 경우에만 기존 항목을 포함해 다시 동기화한다.
        if exc.code != 50240:
            raise
        existing = await bot.http.get_global_commands(bot.application_id)
        entry = next((item for item in existing if item["type"] == 4), None)
        if not entry:
            raise

    fields = ("id", "type", "name", "description", "handler", "contexts", "integration_types",
              "default_member_permissions", "nsfw", "name_localizations", "description_localizations")
    payload = [command.to_dict(bot.tree) for command in bot.tree.get_commands()]
    payload.append({field: entry[field] for field in fields if field in entry})
    return len(await bot.http.bulk_upsert_global_commands(bot.application_id, payload=payload))
