"""discord.py 2.x | 서버 관리 권한으로 ~stat 실행. 멤버 목록과 점검 결과를 DM으로 받습니다."""
import asyncio
import csv
import io
import logging
import os
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

import discord
from discord.ext import commands


def name_key(name):
    return " ".join(unicodedata.normalize("NFKC", name).split())


def csv_text(value):
    # 스프레드시트에서 사용자 입력이 수식으로 해석되는 것을 방지합니다.
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def make_report(members):
    exact = defaultdict(list)
    candidates = defaultdict(list)
    notes = defaultdict(list)
    for member in members:
        name = member.display_name
        exact[name].append(member.id)
        key = name_key(name)
        base = re.sub(r"(?<=.)[A-Z]$", "", key).rstrip()
        candidates[base.casefold()].append(member)
        if member.bot:
            notes[member.id].append("봇 계정")

    duplicates = [ids for ids in exact.values() if len(ids) > 1]
    for ids in duplicates:
        for user_id in ids:
            notes[user_id].append("표시 이름 중복")

    groups = 0
    for group in candidates.values():
        if len({m.display_name for m in group}) > 1:
            groups += 1
            for member in group:
                notes[member.id].append("유사 이름 후보")

    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(["닉네임", "유저명", "ID", "특이사항"])
    for member in sorted(members, key=lambda m: (name_key(m.display_name).casefold(), m.id)):
        writer.writerow([csv_text(member.display_name), csv_text(member.name),
                         str(member.id), ", ".join(notes[member.id])])
    bots = sum(m.bot for m in members)
    summary = (f"전체 {len(members)}계정 (일반 {len(members)-bots}, 봇 {bots})\n"
               f"표시 이름 중복 {len(duplicates)}그룹 · 유사 이름 후보 {groups}그룹")
    if duplicates or groups:
        summary += "\nCSV의 ‘특이사항’ 열을 확인하고 유저명과 ID로 계정을 구별해 주세요."
    return buffer.getvalue().encode("utf-8-sig"), summary


intents = discord.Intents.default()
intents.members = True
intents.message_content = True
bot = commands.Bot(command_prefix="~", intents=intents)


@bot.command()
@commands.guild_only()
@commands.has_guild_permissions(manage_guild=True)
async def stat(ctx):
    """서버 멤버 목록과 동명이인 점검 결과를 DM으로 받습니다."""
    try:
        members = [m async for m in ctx.guild.fetch_members(limit=None)]
    except (discord.HTTPException, discord.ClientException):
        logging.exception("멤버 목록 조회 실패")
        await ctx.reply("멤버 목록을 조회하지 못했습니다. Server Members Intent 설정을 확인하고 다시 시도해 주세요.")
        return
    data, summary = make_report(members)
    try:
        with io.BytesIO(data) as buffer:
            attachment = discord.File(buffer, filename="members.csv")
            await ctx.author.send(content=f"{ctx.guild.name} 멤버 목록\n{summary}", file=attachment,
                                  allowed_mentions=discord.AllowedMentions.none())
    except discord.Forbidden:
        await ctx.reply("DM을 보낼 수 없습니다. 이 서버의 멤버에게서 DM을 받도록 설정한 뒤 다시 실행해 주세요.")
        return
    except discord.HTTPException as exc:
        message = "CSV가 첨부 용량 제한을 초과했습니다." if exc.status == 413 or exc.code == 40005 else "DM 전송에 실패했습니다. 잠시 후 다시 실행해 주세요."
        await ctx.reply(message)
        return
    await ctx.reply("📩 멤버 목록과 점검 결과를 DM으로 보냈습니다.")


@stat.error
async def stat_error(ctx, error):
    if isinstance(error, commands.NoPrivateMessage):
        await ctx.reply("서버 채널에서 ~stat을 실행해 주세요.")
    elif isinstance(error, commands.MissingPermissions):
        await ctx.reply("이 명령에는 ‘서버 관리’ 권한이 필요합니다.")
    else:
        logging.error("~stat 실행 실패", exc_info=(type(error), error, error.__traceback__))
        await ctx.reply("명령 처리에 실패했습니다. 봇 실행 로그를 확인해 주세요.")



def read_setting(env_name, filename):
    path = Path(__file__).with_name(filename)
    if path.is_file():
        value = path.read_text(encoding="utf-8-sig").strip()
        if value:
            return value
    return os.getenv(env_name, "").strip()


SHEET_ID = read_setting("SHEET_ID", "spreadsheet_id.txt")
DISCORD_GUILD_ID = read_setting("DISCORD_GUILD_ID", "server_id.txt")

REGIONS = ("성남", "대전", "청주", "대구", "부산")
DAYS = ("토요일", "일요일")
sync_lock = asyncio.Lock()


MANUAL_RANGE = "A1:Z47"


def manual_assignments(rows):
    rows = rows[:47]
    for i, row in enumerate(rows):
        if any(re.fullmatch(r"↓\s*자동화\s*배치\s*↓", name_key(cell)) for cell in row):
            rows = rows[:i]
            break
    assignments = defaultdict(list)
    found = set()
    # 한 지역은 같은 행의 지역명과 바로 아래 토/일 두 열로 구성됩니다.
    for col in range(max((len(row) for row in rows), default=0)):
        active = None
        for i, row in enumerate(rows):
            cell = name_key(row[col]) if col < len(row) else ""
            if cell in REGIONS:
                active = None
                if i + 1 < len(rows):
                    headings = rows[i + 1]
                    if (len(headings) > col + 2
                            and headings[col].strip() in ("토", "토요일")
                            and headings[col + 2].strip() in ("일", "일요일")):
                        active = cell
                        found.add(cell)
                continue
            if not active:
                continue
            if cell in ("토", "토요일"):
                continue
            for offset, day in ((0, "토요일"), (2, "일요일")):
                if col + offset >= len(row):
                    continue
                name = name_key(row[col + offset])
                if not name or re.search(r"연락\s*완|대타\s*완|원래\s*.*신청자", name):
                    continue
                assignments[name].append(((active, day), True))
    if not found:
        raise ValueError("수동 배치표에서 지역명과 토/일 제목을 찾지 못했습니다.")
    return assignments


def read_assignments(mode):
    import gspread
    client = gspread.service_account(
        filename=str(Path(__file__).with_name("google_credentials.json")),
        scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"],
    )
    book = client.open_by_key(SHEET_ID)
    tabs = book.worksheets()
    configured = read_setting("WORKSHEET_NAME", "worksheet_name.txt")
    title = configured or "배치"
    matches = [tab for tab in tabs if tab.title == title]
    if len(matches) != 1:
        available = ", ".join(tab.title for tab in tabs)
        raise ValueError(
            f"배정표 탭을 특정할 수 없습니다. 현재 문서: {book.title}, 탭: {available}. "
            "spreadsheet_id.txt와 worksheet_name.txt를 확인하세요."
        )
    sheet = matches[0]
    if mode == "수동":
        return manual_assignments(sheet.get(MANUAL_RANGE, pad_values=True))
    rows = sheet.get("A53:Y", pad_values=True)
    if not rows:
        raise ValueError("배치 탭이 비어 있습니다.")
    totals = {}
    for row in rows:
        if len(row) < 25:
            raise ValueError("선택한 탭에 배정 현황 표(U~Y열)가 없습니다.")
        if row[20] in REGIONS and row[21] in DAYS:
            group = (row[20], row[21])
            if group in totals:
                raise ValueError("배치 현황 표에 중복 행이 있습니다.")
            totals[group] = int(row[23]), int(row[24])
    assignments = defaultdict(list)
    for index, group in enumerate((r, d) for r in REGIONS for d in DAYS):
        col = index * 2
        if rows[0][col] != " ".join(group) or group not in totals:
            raise ValueError("배치 탭의 53행 제목 또는 오른쪽 현황 표를 확인하세요.")
        names = [name_key(row[col]) for row in rows[1:] if row[col].strip()]
        seated, waiting = totals[group]
        if seated < 0 or waiting < 0 or seated + waiting != len(names):
            raise ValueError("배치 명단과 인원 합계가 다릅니다. 배정표를 갱신하세요.")
        for i, name in enumerate(names):
            assignments[name].append((group, i < seated))
    return assignments


def role_change_lines(changed):
    lines = [f"[역할 변경 내역 · {len(changed)}명]"]
    for member, added, removed in changed.values():
        parts = [f"{member.display_name} (@{member.name}, {member.id})"]
        if added:
            parts.append("부여 " + ", ".join(sorted(added)))
        if removed:
            parts.append("회수 " + ", ".join(sorted(removed)))
        lines.append(" | ".join(parts))
    if not changed:
        lines.append("변경 없음")
    return lines


async def sync_roles(guild, selected=None):
    async with sync_lock:
        mode_file = Path(__file__).with_name("assignment_mode.txt")
        mode = selected or read_setting("ASSIGNMENT_MODE", "assignment_mode.txt") or "자동"
        if mode not in ("수동", "자동"):
            raise ValueError("배치 기준은 수동 또는 자동으로 지정하세요.")
        assignments = await asyncio.to_thread(read_assignments, mode)
        if selected:
            temporary = mode_file.with_suffix(".tmp")
            temporary.write_text(mode, encoding="utf-8")
            temporary.replace(mode_file)
        members = defaultdict(list)
        everyone = [m async for m in guild.fetch_members(limit=None)]
        candidates_by_id = defaultdict(list)
        families = defaultdict(list)
        for name in assignments:
            families[re.sub(r"(?<=.)[A-Z]$", "", name)].append(name)
        for member in everyone:
            if member.bot:
                continue
            nickname = name_key(member.display_name)
            for base, names in families.items():
                hits = [name for name in names if name and name in nickname]
                # 구분자 없이 본명만 사용한 동명이인은 운영진이 확인합니다.
                if not hits and len(names) > 1 and base in nickname:
                    hits = names
                for name in hits:
                    members[name].append(member)
                    candidates_by_id[member.id].append(name)

        changed = {}
        results = {}
        details = []
        changes = []
        for name, entries in assignments.items():
            matches = members[name]
            for group, seated in entries:
                if not matches:
                    status = "일치 계정 없음"
                elif len(matches) != 1 or len(entries) != 1 or len(candidates_by_id[matches[0].id]) != 1:
                    status = "동명이인 확인"
                elif not seated:
                    status = "대기"
                else:
                    status = "확정"
                    changes.append((matches[0], group))
                details.append((name, group, seated, status, matches))

        required = {label for _, group in changes for label in group}
        roles = {}
        problems = {}
        for label in (*REGIONS, *DAYS):
            found = [r for r in guild.roles if r.name == label]
            if found:
                role = found[0]
                if len(found) != 1 or role.managed or role.permissions.value or role >= guild.me.top_role:
                    problems[label] = "역할 이름 중복·권한·순서 확인"
                else:
                    roles[label] = role
            elif label in required:
                try:
                    roles[label] = await guild.create_role(name=label, permissions=discord.Permissions.none(),
                                                           reason="대회 참가자 배정")
                except discord.HTTPException as exc:
                    problems[label] = f"생성 실패 HTTP {exc.status}/{exc.code}"

        for member, group in changes:
            blocked = [label for label in problems if label in group or
                       any(r.name == label for r in member.roles)]
            if blocked:
                results[member.id] = " / ".join(f"{label}: {problems[label]}" for label in blocked)
                continue
            desired = {roles[label] for label in group}
            current = set(member.roles)
            actions = [("부여", r) for r in desired - current]
            actions.extend(("회수", r) for r in (current & set(roles.values())) - desired)
            result = []
            for action, role in actions:
                try:
                    method = member.add_roles if action == "부여" else member.remove_roles
                    await method(role, reason="대회 배정표 반영")
                    _, added, removed = changed.setdefault(member.id, (member, [], []))
                    (added if action == "부여" else removed).append(role.name)
                    result.append(f"{role.name} {action} 완료")
                except discord.HTTPException as exc:
                    result.append(f"{role.name}({role.id}) {action} 실패 HTTP {exc.status}/{exc.code}")
                    logging.warning("서버 %s · 멤버 %s · %s", guild.id, member.id, result[-1])
                    break
            results[member.id] = " / ".join(result) or "이미 일치"

        source = MANUAL_RANGE if mode == "수동" else "A53:Y"
        summary = [f"{guild.name} · {mode} 배치 · 서버 전체 {len(everyone)}계정 · 배치표 {len(details)}건 · 확정 매칭 {len(changes)}명",
                 f"조회 범위 {source} · 고유 이름 {len(assignments)}개"]
        lines = [*role_change_lines(changed), "", "[시트 동명이인]"]
        for base, names in families.items():
            count = sum(len(assignments[name]) for name in names)
            if count > 1:
                labels = [f"{n} ×{len(assignments[n])}" for n in names]
                lines.append(f"{base} ({count}건) | {', '.join(labels)}")
        if lines[-1] == "[시트 동명이인]":
            lines.append("없음")
        for heading, target in [("동명이인·중복 후보 확인", "동명이인 확인"),
                                ("시트에 있으나 디코 닉네임 일치 없음", "일치 계정 없음")]:
            section = []
            seen = set()
            for name, _, _, status, matches in details:
                if status != target or name in seen:
                    continue
                seen.add(name)
                entries = assignments[name]
                groups = defaultdict(int)
                for group, seated in entries:
                    groups[" ".join(group) + ("" if seated else " (대기)")] += 1
                labels = ", ".join(g if n == 1 else f"{g} ×{n}" for g, n in groups.items())
                accounts = ", ".join(f"{m.display_name} (@{m.name}, {m.id})" for m in matches)
                section.append(f"{name} | {labels} | {accounts or '후보 없음'}")
            lines.extend(["", f"[{heading} · 이름 {len(section)}개]", *section])
        print("\n".join(lines), flush=True)
        lines.extend(["", *summary, "", "[배치표 전원]"])
        for name, group, seated, status, matches in details:
            state = results.get(matches[0].id, status) if len(matches) == 1 else status
            lines.append(f"{name} | {' '.join(group)} | {'확정' if seated else '대기'} | {state}")
        lines.extend(["", "[서버 전체 계정]"])
        for member in sorted(everyone, key=lambda m: (name_key(m.display_name), m.id)):
            names = candidates_by_id[member.id]
            state = "봇" if member.bot else "시트 후보: " + ", ".join(names) if names else "배치표 이름 없음"
            lines.append(f"{member.display_name} | {member.name} | {member.id} | {results.get(member.id, state)}")
        return "\n".join(lines)


@bot.command(name="역할동기화")
@commands.guild_only()
@commands.has_guild_permissions(manage_guild=True)
async def role_command(ctx, *, mode=None):
    if str(ctx.guild.id) != DISCORD_GUILD_ID:
        await ctx.reply("설정된 대회 서버에서 실행해 주세요.")
        return
    if mode is not None and mode not in ("자동", "수동"):
        await ctx.reply("사용법: ~역할동기화 [자동 또는 수동]")
        return
    
    print(f"[역할동기화] {ctx.author} 요청 · {mode or '저장된 기준'}", flush=True)
    try:
        report = await sync_roles(ctx.guild, mode)
    except Exception:
        logging.exception("역할 동기화 실패")
        await ctx.reply("동기화 실패. 봇 실행 창의 오류를 확인해 주세요.")
        return
    with io.BytesIO(report.encode("utf-8-sig")) as data:
        await ctx.author.send(file=discord.File(data, filename="역할동기화.txt"))


@bot.command(name="역할초기화")
@commands.guild_only()
@commands.has_guild_permissions(manage_guild=True)
async def reset_roles(ctx):
    guild = ctx.guild
    if str(guild.id) != DISCORD_GUILD_ID:
        await ctx.reply("설정된 대회 서버에서 실행해 주세요.")
        return
    print(f"[역할초기화] {ctx.author} 요청", flush=True)
    removed = 0
    changed = {}
    issues = []
    async with sync_lock:
        try:
            roles = await guild.fetch_roles()
            removable = set()
            for label in (*REGIONS, *DAYS):
                matches = [r for r in roles if r.name == label]
                if not matches:
                    continue
                role = matches[0]
                if (len(matches) != 1 or role.managed or role.permissions.value
                        or role >= guild.me.top_role):
                    issues.append(f"{label}: 같은 이름의 역할, 권한 또는 역할 순서 확인")
                    continue
                removable.add(role)
            async for member in guild.fetch_members(limit=None):
                for role in removable.intersection(member.roles):
                    try:
                        await member.remove_roles(role, reason="대회 역할 초기화")
                        removed += 1
                        _, _, revoked = changed.setdefault(member.id, (member, [], []))
                        revoked.append(role.name)
                    except discord.HTTPException as exc:
                        issues.append(f"{member.display_name} ({member.id}) | {role.name} | {exc}")
        except discord.HTTPException as exc:
            issues.append(f"서버 조회 중단: {exc}")
    summary = (f"역할 회수 {removed}건 · 변경 계정 {len(changed)}개 · 확인 필요 {len(issues)}건. "
               "다시 배정하려면: ~역할동기화")
    lines = [*role_change_lines(changed), "", summary]
    if issues:
        lines.extend(["", "[확인 필요]", *issues])
    report = "\n".join(lines)
    print(report, flush=True)
    await ctx.reply(summary)
    with io.BytesIO(report.encode("utf-8-sig")) as data:
        await ctx.author.send(file=discord.File(data, filename="역할초기화결과.txt"))


if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token:
        path = Path(__file__).with_name("discord_token.txt")
        if path.is_file():
            token = path.read_text(encoding="utf-8-sig").strip()
    if not token:
        raise SystemExit("DISCORD_TOKEN 환경 변수 또는 discord_token.txt에 봇 토큰을 입력해 주세요.")
    bot.run(token)
