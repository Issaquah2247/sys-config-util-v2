# Mira Bot - Wild West Discord Bot 
# Howdy, partner! I'm Mira, your Wild West companion. Join a gang, rob banks, trade contraband,
# and build your fortune in the frontier. With gangs like the Daltons, Wild Bunch, and Josie Gang,
# every day is a new adventure. Will you be an outlaw or keep the peace? The choice is yours!

# Trigger rebuild
import discord
from discord.ext import commands
from discord import app_commands
from dotenv import load_dotenv
import os
import sys
import json
import random
import asyncio
import time
from datetime import timedelta
import sqlite3

try:
    from google import genai
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False

# ---------------- Bot configuration ----------------
# Editable from the startup settings screen, saved to bot_config.json
CONFIG_DEFAULTS = {
    "prefix": "!",
    "starting_money": 100,
    "work_cooldown": 60,
    "rob_cooldown": 60,
    "beg_cooldown": 30,
    "crime_cooldown": 300,
    "gamble_cooldown": 15,
    "slots_cooldown": 15,
    "gamble_win_rate": 0.45,
    "gemini_enabled": False,  # kill switch: Mira's AI brain stays off unless YOU enable it
}
CONFIG = dict(CONFIG_DEFAULTS)
if os.path.exists("bot_config.json"):
    try:
        with open("bot_config.json") as f:
            CONFIG.update(json.load(f))
    except Exception:
        pass


def save_config():
    with open("bot_config.json", "w") as f:
        json.dump(CONFIG, f, indent=2)

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.guilds = True

bot = commands.Bot(command_prefix=CONFIG["prefix"], intents=intents, help_command=None)

def init_db():
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    # New players start with the configured starting money
    c.execute(f'''CREATE TABLE IF NOT EXISTS users
                 (user_id INTEGER PRIMARY KEY, money INTEGER DEFAULT {int(CONFIG["starting_money"])},
                  gang TEXT, role TEXT, bounty INTEGER DEFAULT 0, arrests INTEGER DEFAULT 0,
                  bank INTEGER DEFAULT 0, last_daily INTEGER DEFAULT 0, daily_streak INTEGER DEFAULT 0)''')
    c.execute('''CREATE TABLE IF NOT EXISTS drugs
                 (user_id INTEGER, drug_type TEXT, quantity INTEGER,
                  PRIMARY KEY (user_id, drug_type))''')
    c.execute('''CREATE TABLE IF NOT EXISTS properties
                                  (user_id INTEGER,  property_type TEXT, property_name TEXT,
                  PRIMARY KEY (user_id, property_type))''')
    c.execute('''CREATE TABLE IF NOT EXISTS horses
                 (user_id INTEGER PRIMARY KEY, horse_type TEXT, horse_name TEXT)''')
    conn.commit()
    conn.close()

def migrate_db():
    """Add newer columns/tables to databases created by older bot versions."""
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    for col in ["bank INTEGER DEFAULT 0", "last_daily INTEGER DEFAULT 0", "daily_streak INTEGER DEFAULT 0"]:
        try:
            c.execute(f"ALTER TABLE users ADD COLUMN {col}")
        except sqlite3.OperationalError:
            pass  # column already exists
    c.execute('''CREATE TABLE IF NOT EXISTS items
                 (user_id INTEGER, item_type TEXT, quantity INTEGER,
                  PRIMARY KEY (user_id, item_type))''')
    conn.commit()
    conn.close()

init_db()
migrate_db()

GANGS = {
    "daltons": {"name": "Daltons Gang", "color": 0xFF0000, "emoji": "🔴"},
    "wildbunch": {"name": "Wild Bunch", "color": 0x00FF00, "emoji": "🟢"},
    "josie": {"name": "Josie Gang", "color": 0x0000FF, "emoji": "🔵"},
    "officers": {"name": "Law Officers", "color": 0xFFD700, "emoji": "⭐"},
    "bankers": {"name": "Town Bankers", "color": 0x964B00, "emoji": "💰"}
}

ROLES = ["Leader", "Planner", "Muscle", "Robber", "Horse Manager", "Town Drunk", "Weapons Master", "Medic"]

DRUGS = {
    "opium": {"name": "Opium", "base_price": 50},
    "whiskey": {"name": "Whiskey", "base_price": 30},
    "tobacco": {"name": "Tobacco", "base_price": 20}
}

# Wild West Houses - Period-accurate frontier dwellings
HOUSES = {
    "tent": {"name": "Canvas Tent", "price": 100, "emoji": "⛺", "description": "Basic shelter from the elements"},
    "cabin": {"name": "Wooden Cabin", "price": 500, "emoji": "🏚️", "description": "Small pioneer homestead"},
    "ranch": {"name": "Ranch House", "price": 1500, "emoji": "🏡", "description": "Sturdy frontier ranch"},
    "saloon": {"name": "Saloon", "price": 3000, "emoji": "🍺", "description": "Profitable business establishment"},
    "manor": {"name": "Victorian Manor", "price": 7500, "emoji": "🏰", "description": "Luxurious estate for wealthy frontier folk"}
}

# Wild West Horses - Period-accurate breeds
HORSES = {
    "mare": {"name": "Old Mare", "price": 150, "emoji": "🐴", "speed": 1, "description": "Slow but dependable work horse"},
    "mustang": {"name": "Wild Mustang", "price": 400, "emoji": "🏇", "speed": 3, "description": "Fast and untamed"},
    "thoroughbred": {"name": "Thoroughbred", "price": 800, "emoji": "🐎", "speed": 4, "description": "Racing champion"},
    "warhorse": {"name": "War Horse", "price": 1200, "emoji": "⚔️", "speed": 3, "description": "Battle-tested and strong"},
    "arabian": {"name": "Arabian", "price": 2500, "emoji": "✨", "speed": 5, "description": "Elite speed and endurance"}
}

HEIST_QUESTIONS = [
    {"q": "What year did Wild West begin?", "a": ["1865", "1860"], "hints": ["After Civil War"]},
    {"q": "Famous outlaw?", "a": ["jesse james", "billy the kid", "butch cassidy"], "hints": ["Gang leader"]},
    {"q": "Cowboy weapon?", "a": ["revolver", "colt", "six shooter"], "hints": ["Handheld gun"]},
    {"q": "What did cowboys ride?", "a": ["horse"], "hints": ["Four legs"]},
    {"q": "Wild West town?", "a": ["tombstone", "dodge city", "deadwood"], "hints": ["Gunfights"]}
]

# Dank Memer-style shop
SHOP_ITEMS = {
    "padlock": {"name": "Padlock", "price": 300, "emoji": "🔒",
                "description": "Blocks one robbery attempt against you (passive)"},
    "bounty_wash": {"name": "Bounty Wash", "price": 750, "emoji": "🧹",
                    "description": f"Clears $500 of bounty (use with {CONFIG['prefix']}use)"},
    "lawyer": {"name": "High-Priced Lawyer", "price": 2500, "emoji": "⚖️",
               "description": f"Clears ALL of your bounty (use with {CONFIG['prefix']}use)"},
}

# Dank Memer-style crimes: (description, min_payout, max_payout, success_rate)
CRIMES = [
    ("picked a drunk cowboy's pocket", 50, 200, 0.70),
    ("rustled cattle under moonlight", 100, 400, 0.60),
    ("robbed the stagecoach", 200, 600, 0.55),
    ("held up the saloon", 150, 500, 0.60),
    ("cracked the bank vault", 500, 1500, 0.35),
]

def get_user(user_id):
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    user = c.fetchone()
    if not user:
        c.execute("INSERT INTO users (user_id) VALUES (?)", (user_id,))
        conn.commit()
        user = c.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
    conn.close()
    return user

def update_money(user_id, amount):
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    # Clamp at zero so balances can never go negative
    c.execute("UPDATE users SET money = MAX(money + ?, 0) WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()

def add_bounty(user_id, amount):
    """Raise a player's bounty. Crimes have consequences, partner."""
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    c.execute("UPDATE users SET bounty = bounty + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()

@bot.event
async def on_ready():
    print("\n" + "="*60)
    print("🤠 MIRA BOT - WILD WEST DISCORD BOT".center(60))
    print("="*60)
    print(f"\nBot User: {bot.user}")
    print(f"Bot ID: {bot.user.id}")
    print(f"Servers: {len(bot.guilds)}")
    print("\n" + "-"*60)
    print("AVAILABLE COMMANDS:".center(60))
    print("-"*60)
    print("\n📋 Basic Commands:")
    print("  !mira - Introduction to Mira")
    print("  !help - Complete command guide")
    print("  !balance or !bal - Check cash and stats")
    print("\n🎯 Gang Commands:")
    print(f"  {CONFIG['prefix']}joingang [gang] - Join a gang")
    print("    Available: daltons, wildbunch, josie, officers, bankers")
    print("  !assignrole [@member] [role] - Assign roles (Leader only)")
    print("\n💰 Economy Commands:")
    print("  !work - Earn money from jobs")
    print("  !makedrug [type] [amount] - Craft drugs")
    print("  !selldrug [type] [amount] - Sell your drugs")
    print("    Types: opium, whiskey, tobacco")
    print("\n🏦 Action Commands:")
    print("  !heist - Start a bank heist (requires gang)")
    print("  !rob [@member] - Attempt to rob another player")
    print("  !duel [@member] [amount] - Challenge to a duel")
    print("\n🏠 Property Commands:")
    print("  !buyhouse [type] - Purchase frontier property")
    print("  !buyhorse [type] - Buy a Wild West horse")
    print("  !property - View your properties and horses")
    print("  Houses: tent, cabin, ranch, saloon, manor")
    print(" Horses: mare, mustang, thoroughbred, warhorse, arabian")
    print("  !arrest [@member] - Arrest outlaws (Officers only)")
    print("\n💎 Admin Commands (Owner Only):")
    print("  !addmoney [@member] [amount] - Add money to a user")
    print(" !addmoney [amount] - Add money to yourself")
    print("\n" + "="*60)

    # Sync slash commands
    await bot.tree.sync()
    print("🔄 Slash commands synced!")
    print("✅ BOT IS ONLINE AND READY!".center(60))
    print("="*60 + "\n")
@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandOnCooldown):
        await ctx.send(f"⏳ Slow down, partner! Try again in {error.retry_after:.0f}s.")

def ask_mira(api_key, message):
    """Ask Gemini-powered Mira something. Runs in a thread so it never blocks the bot."""
    client = genai.Client(api_key=api_key)
    resp = client.models.generate_content(
        model="gemini-2.0-flash",
        contents=(
            "You are Mira, a sassy Wild West saloon owner — a short gal with curly brown hair "
            "who runs the whole frontier town. You're playful, bold, a little flirty, and full of "
            "western slang (howdy, partner, reckon, yeehaw). You run an economy game with gangs, "
            "heists, robberies, bounties, and a general store. Keep replies under 60 words. "
            "Never break character. Never mention you're an AI.\n\n"
            f"A cowpoke says to you: {message}"
        ),
    )
    return resp.text.strip()

@bot.hybrid_command(name='mira')
@commands.cooldown(1, 10, commands.BucketType.user)
async def mira_intro(ctx, *, message: str = None):
    if not message:
        p = CONFIG["prefix"]
        embed = discord.Embed(title="🤠 Howdy! I'm Mira!",
            description="Short gal with curly brown hair running the Wild West!\n\n"
                        f"**Commands:** {p}balance, {p}joingang, {p}work, {p}makedrug, {p}selldrug, {p}heist, {p}rob, {p}duel, {p}arrest\n\n"
                        f"Psst... talk to me with `{p}mira <message>` 💬",
            color=0xD4AF37)
        await ctx.send(embed=embed)
        return
    api_key = os.getenv('GEMINI_API_KEY')
    if not CONFIG.get("gemini_enabled"):
        await ctx.send("🧠 Mira's brain is switched off! Only the boss can flip it on in the bot's startup settings.")
        return
    if not api_key or not HAS_GENAI:
        await ctx.send("🧠 My brain's enabled but the key isn't installed! The boss needs to add a `GEMINI_API_KEY` to the `.env` file.")
        return
    async with ctx.typing():
        try:
            reply = await asyncio.to_thread(ask_mira, api_key, message)
        except Exception:
            await ctx.send("🤠 Whoa, my tongue got all twisted up. Try talkin' to me again in a bit, sugar.")
            return
    await ctx.send(f"🤠 **Mira:** {reply[:1800]}")

@bot.hybrid_command(name='balance', aliases=['bal'])
async def balance(ctx, member: discord.Member = None):
    member = member or ctx.author
    user = get_user(member.id)
    embed = discord.Embed(title=f"💰 {member.display_name}",
        description=f"💵 Wallet: ${user[1]}\n🏦 Bank: ${user[6]}\nGang: {user[2] or 'None'}\nRole: {user[3] or 'None'}\nBounty: ${user[4]}",
        color=0xFFD700)
    await ctx.send(embed=embed)

@bot.hybrid_command(name='joingang', aliases=['joinggang'])
async def join_gang(ctx, gang_name: str):
    gang_name = gang_name.lower()
    if gang_name not in GANGS:
        await ctx.send(f"❌ Invalid! Choose: {', '.join(GANGS.keys())}")
        return
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    c.execute("UPDATE users SET gang = ? WHERE user_id = ?", (gang_name, ctx.author.id))
    conn.commit()
    conn.close()
    await ctx.send(f"{GANGS[gang_name]['emoji']} Joined **{GANGS[gang_name]['name']}**!")

@bot.hybrid_command(name='leavegang')
async def leave_gang(ctx):
    user = get_user(ctx.author.id)
    if not user[2]:
        await ctx.send("❌ You're not in a gang!")
        return
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    c.execute("UPDATE users SET gang = NULL, role = NULL WHERE user_id = ?", (ctx.author.id,))
    conn.commit()
    conn.close()
    await ctx.send("👋 You left your gang. The frontier is lonely...")

@bot.hybrid_command(name='ganginfo')
async def gang_info(ctx):
    user = get_user(ctx.author.id)
    if not user[2]:
        await ctx.send(f"❌ You're not in a gang! Join one with `{CONFIG['prefix']}joingang`.")
        return
    gang = GANGS[user[2]]
    embed = discord.Embed(title=f"{gang['emoji']} {gang['name']}", color=gang['color'])
    embed.add_field(name="Your role", value=user[3] or "No role yet", inline=True)
    embed.add_field(name="Your bounty", value=f"${user[4]}", inline=True)
    await ctx.send(embed=embed)

@bot.hybrid_command(name='work')
@commands.cooldown(1, CONFIG["work_cooldown"], commands.BucketType.user)
async def work(ctx):
    jobs = [
        ("mined gold", random.randint(20, 50)),
        ("herded cattle", random.randint(15, 40)),
        ("worked the saloon", random.randint(15, 35)),
        ("fixed the railroad", random.randint(25, 55)),
        ("delivered mail", random.randint(10, 30)),
        ("broke wild horses", random.randint(20, 45)),
        ("panned the river", random.randint(15, 40)),
    ]
    job, pay = random.choice(jobs)
    update_money(ctx.author.id, pay)
    await ctx.send(f"💼 {job} → **${pay}**")

@bot.hybrid_command(name='makedrug')
async def make_drug(ctx, drug_type: str, amount: int = 1):
    drug_type = drug_type.lower()
    if amount < 1:
        await ctx.send("❌ Amount must be at least 1!")
        return
    if drug_type not in DRUGS:
        await ctx.send(f"❌ Choose: {', '.join(DRUGS.keys())}")
        return
    cost = int(DRUGS[drug_type]['base_price'] * amount * 0.5)
    user = get_user(ctx.author.id)
    if user[1] < cost:
        await ctx.send(f"❌ Need ${cost}!")
        return
    update_money(ctx.author.id, -cost)
    add_bounty(ctx.author.id, 2 * amount)
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    c.execute("INSERT INTO drugs VALUES (?, ?, ?) ON CONFLICT(user_id, drug_type) DO UPDATE SET quantity = quantity + ?",
              (ctx.author.id, drug_type, amount, amount))
    conn.commit()
    conn.close()
    await ctx.send(f"🧪 Made {amount} {DRUGS[drug_type]['name']}!")

@bot.hybrid_command(name='selldrug')
async def sell_drug(ctx, drug_type: str, amount: int = 1):
    drug_type = drug_type.lower()
    if amount < 1:
        await ctx.send("❌ Amount must be at least 1!")
        return
    if drug_type not in DRUGS:
        await ctx.send(f"❌ Choose: {', '.join(DRUGS.keys())}")
        return
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    result = c.execute("SELECT quantity FROM drugs WHERE user_id=? AND drug_type=?", (ctx.author.id, drug_type)).fetchone()
    if not result or result[0] < amount:
        await ctx.send("❌ Don't have enough!")
        conn.close()
        return
    price = int(DRUGS[drug_type]['base_price'] * amount * random.uniform(0.8, 1.5))
    c.execute("UPDATE drugs SET quantity = quantity - ? WHERE user_id=? AND drug_type=?", (amount, ctx.author.id, drug_type))
    conn.commit()
    conn.close()
    update_money(ctx.author.id, price)
    add_bounty(ctx.author.id, 5 * amount)
    await ctx.send(f"💰 Sold for **${price}**! (+${5 * amount} bounty)")

@bot.hybrid_command(name='inventory', aliases=['inv'])
async def inventory(ctx):
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    drugs = c.execute("SELECT drug_type, quantity FROM drugs WHERE user_id=? AND quantity > 0",
                      (ctx.author.id,)).fetchall()
    conn.close()
    if not drugs:
        await ctx.send(f"🎒 Your saddlebags are empty! Craft goods with `{CONFIG['prefix']}makedrug`.")
        return
    lines = [f"🧪 **{DRUGS[d[0]]['name']}** x{d[1]}" for d in drugs]
    embed = discord.Embed(title=f"🎒 {ctx.author.display_name}'s Inventory",
                          description="\n".join(lines), color=0x8B4513)
    await ctx.send(embed=embed)

@bot.hybrid_command(name='heist')
@commands.cooldown(1, 300, commands.BucketType.guild)
async def heist(ctx):
    user = get_user(ctx.author.id)
    if not user[2]:
        await ctx.send("❌ Need gang!")
        return
    embed = discord.Embed(title="🏦 HEIST!", description=f"{ctx.author.display_name} planning heist!\nReact ✅ (30s)", color=0xFF0000)
    msg = await ctx.send(embed=embed)
    await msg.add_reaction("✅")
    await asyncio.sleep(30)
    msg = await ctx.channel.fetch_message(msg.id)
    participants = [ctx.author]
    for reaction in msg.reactions:
        if str(reaction.emoji) == "✅":
            async for user in reaction.users():
                if not user.bot and user != ctx.author:
                    participants.append(user)
    questions = random.sample(HEIST_QUESTIONS, 3)
    correct = 0
    for i, q in enumerate(questions, 1):
        await ctx.send(f"**Q{i}:** {q['q']}")
        def check(m):
            return m.author in participants and m.channel == ctx.channel
        try:
            answer = await bot.wait_for('message', timeout=20.0, check=check)
            if any(a in answer.content.lower() for a in q['a']):
                correct += 1
                await ctx.send("✅")
            else:
                await ctx.send(f"❌ Hint: {q['hints'][0]}")
        except asyncio.TimeoutError:
            await ctx.send("⏰")
    if correct >= 2:
        reward = random.randint(500, 1500) // len(participants)
        for p in participants:
            get_user(p.id)
            update_money(p.id, reward)
            add_bounty(p.id, 200)
        await ctx.send(f"🎉 SUCCESS! +${reward} each! (+$200 bounty each)")
    else:
        for p in participants:
            get_user(p.id)
            add_bounty(p.id, 50)
        await ctx.send(f"❌ FAILED! {correct}/3 (+$50 bounty — they saw your faces)")

@bot.hybrid_command(name='rob')
@commands.cooldown(1, CONFIG["rob_cooldown"], commands.BucketType.user)
async def rob(ctx, member: discord.Member):
    if member.bot or member == ctx.author:
        await ctx.send("❌ You can't rob them, partner!")
        return
    get_user(ctx.author.id)
    target = get_user(member.id)
    if target[1] < 50:
        await ctx.send("❌ Too broke!")
        return
    # Padlock blocks the robbery and gets consumed
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    padlock = c.execute("SELECT quantity FROM items WHERE user_id=? AND item_type='padlock'",
                        (member.id,)).fetchone()
    if padlock and padlock[0] > 0:
        c.execute("UPDATE items SET quantity = quantity - 1 WHERE user_id=? AND item_type='padlock'",
                  (member.id,))
        conn.commit()
        conn.close()
        add_bounty(ctx.author.id, 25)
        await ctx.send(f"🔒 {member.display_name} had a padlock! Robbery blocked. (+$25 bounty)")
        return
    conn.close()
    if random.random() < 0.5:
        stolen = int(target[1] * random.uniform(0.1, 0.3))
        bounty = max(25, stolen // 5)
        update_money(ctx.author.id, stolen)
        update_money(member.id, -stolen)
        add_bounty(ctx.author.id, bounty)
        await ctx.send(f"💰 Stole ${stolen}! (+${bounty} bounty)")
    else:
        add_bounty(ctx.author.id, 25)
        await ctx.send("❌ Failed! (+$25 bounty — attempted robbery)")

@bot.hybrid_command(name='duel')
async def duel(ctx, member: discord.Member, amount: int):
    if member.bot or member == ctx.author:
        await ctx.send("❌ You can't duel them, partner!")
        return
    if amount < 1:
        await ctx.send("❌ Bet must be at least $1!")
        return
    user = get_user(ctx.author.id)
    target = get_user(member.id)
    if user[1] < amount or target[1] < amount:
        await ctx.send("❌ Can't afford!")
        return
    await ctx.send(f"🔫 {member.mention} accept ${amount} duel? (yes/no)")
    def check(m):
        return m.author == member and m.channel == ctx.channel
    try:
        msg = await bot.wait_for('message', timeout=30.0, check=check)
        if msg.content.lower() != 'yes':
            await ctx.send("❌ Declined!")
            return
    except asyncio.TimeoutError:
        await ctx.send("⏰ Duel expired — no answer!")
        return
    winner = random.choice([ctx.author, member])
    loser = member if winner == ctx.author else ctx.author
    update_money(winner.id, amount)
    update_money(loser.id, -amount)
    await ctx.send(f"🎯 {winner.mention} won ${amount}!")

@bot.hybrid_command(name='arrest')
@commands.has_permissions(moderate_members=True)
async def arrest(ctx, member: discord.Member):
    user = get_user(ctx.author.id)
    if user[2] != 'officers':
        await ctx.send("❌ Officers only!")
        return
    if member.bot or member == ctx.author:
        await ctx.send("❌ You can't arrest them, partner!")
        return
    target = get_user(member.id)
    if target[4] <= 0:
        await ctx.send(f"❌ {member.display_name} is clean — no bounty!")
        return
    bounty = target[4]
    fine = int(target[1] * 0.2)
    reward = 50 + int(bounty * 0.1)
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    c.execute("UPDATE users SET bounty = 0, arrests = arrests + 1, money = MAX(money - ?, 0) WHERE user_id = ?",
              (fine, member.id))
    conn.commit()
    conn.close()
    update_money(ctx.author.id, reward)
    timeout_mins = random.randint(5, 20)
    try:
        await member.timeout(timedelta(minutes=timeout_mins), reason="Arrested")
        await ctx.send(f"👮 Arrested {member.mention} for **{timeout_mins} mins**!\n"
                       f"💰 Fine: ${fine} | ⭐ Bounty cleared: ${bounty}\n"
                       f"🎖️ Officer reward: **${reward}**")
    except Exception:
        await ctx.send(f"👮 {member.mention} fined **${fine}**, bounty cleared (**${bounty}**)!\n"
                       f"🎖️ Officer reward: **${reward}**\n"
                       f"⚠️ Timeout failed — check my permissions!")

@bot.hybrid_command(name='assignrole')
async def assign_role(ctx, member: discord.Member, role: str):
    user = get_user(ctx.author.id)
    if user[3] != 'Leader':
        await ctx.send("❌ Leaders only!")
        return
    if role not in ROLES:
        await ctx.send(f"❌ Choose: {', '.join(ROLES)}")
        return
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    c.execute("UPDATE users SET role = ? WHERE user_id = ?", (role, member.id))
    conn.commit()
    conn.close()
    await ctx.send(f"✅ {member.mention} → **{role}**!")

@bot.hybrid_command()
async def help(ctx):
    """Display all available commands and bot information"""
    p = CONFIG["prefix"]
    embed = discord.Embed(
        title="🤠 Howdy, Partner! - Mira's Command Guide",
        description="Howdy, partner! I'm Mira, your Wild West companion. Join a gang, rob banks, trade contraband, and build your fortune in the frontier!",
        color=0xD4AF37
    )
    
    # About Me section
    embed.add_field(
        name="📖 About Me",
        value="I'm Mira, a short gal with brown curly hair and blue eyes, here to guide you through the Wild West. Whether you're an outlaw or lawkeeper, I've got your back!",
        inline=False
    )
    
    # Gang Commands
    embed.add_field(
        name="🎯 Gang Commands",
        value=(
            f"**{p}joingang [gang]** - Join one of the frontier gangs\n"
            "Available: `daltons`, `wildbunch`, `josie`, `officers`, `bankers`\n\n"
            f"**{p}leavegang** - Leave your current gang\n"
            f"**{p}ganginfo** - See your gang's details"
        ),
        inline=False
    )
    
    # Role Commands
    embed.add_field(
        name="🎭 Role System",
        value=(
            f"**{p}assignrole [@member] [role]** - Assign roles (Leader only)\n"
            "Roles: `Leader`, `Planner`, `Muscle`, `Robber`, `Horse Manager`, `Town Drunk`, `Weapons Master`, `Medic`"
        ),
        inline=False
    )
    
    # Economy Commands
    embed.add_field(
        name="💰 Economy & Trading",
        value=(
            f"**{p}balance** - Check your cash stash\n"
            f"**{p}work** - Earn money from jobs (1 min cooldown)\n"
            f"**{p}makedrug [type] [amount]** - Craft goods\n"
            f"**{p}selldrug [type] [amount]** - Sell your goods\n"
            f"**{p}inventory** - Check your supplies\n"
            "Available goods: `opium`, `whiskey`, `tobacco`"
        ),
        inline=False
    )
    
    # Action Commands
    embed.add_field(
        name="🏦 Actions & Heists",
        value=(
            f"**{p}heist** - Rob the bank with your gang (risky business!)\n"
            f"**{p}rob [@member]** - Attempt to rob another player\n"
            f"**{p}duel [@member] [amount]** - Challenge someone to a duel\n"
            f"**{p}arrest [@member]** - Arrest wanted outlaws (Officers only)\n"
            f"**{p}profile** - View your outlaw profile\n"
            f"**{p}leaderboard** - Richest players\n"
            f"**{p}wanted** - Most wanted outlaws"
        ),
        inline=False
    )

    # Bounty system explainer
    embed.add_field(
        name="⭐ Bounty System",
        value=(
            "Crimes raise your bounty: robbing, heists, and trading contraband\n"
            f"all put a price on your head. Officers can `{p}arrest` wanted outlaws —\n"
            "clearing their bounty, fining 20% of their cash, and earning a reward.\n"
            f"Check `{p}wanted` to see who's got a price on their head!"
        ),
        inline=False
    )

    # Dank Memer-style commands
    embed.add_field(
        name="🎰 Grind & Gamble",
        value=(
            f"**{p}beg** - Beg for spare change\n"
            f"**{p}daily** - Daily reward (streaks pay more!)\n"
            f"**{p}crime** - Commit a crime (big risk, big reward)\n"
            f"**{p}gamble [amount]** - Double or nothing\n"
            f"**{p}slots [amount]** - Spin the slot machine\n"
            f"**{p}deposit [amount|all]** / **{p}withdraw [amount|all]** - Bank (safe from rob!)\n"
            f"**{p}bank** - Check wallet + bank\n"
            f"**{p}give [@member] [amount]** - Give money to someone\n"
            f"**{p}shop** / **{p}buy [item]** / **{p}use [item]** - General store"
        ),
        inline=False
    )

    # Property Commands
    embed.add_field(
        name="🏠 Property & Horses",
        value=(
            f"**{p}buyhouse [type]** - Purchase frontier property\n"
            "Types: `tent`, `cabin`, `ranch`, `saloon`, `manor`\n\n"
            f"**{p}buyhorse [type]** - Buy a Wild West horse\n"
            "Types: `mare`, `mustang`, `thoroughbred`, `warhorse`, `arabian`\n\n"
            f"**{p}sellhorse** - Sell your horse (50% back)\n"
            f"**{p}property** - View your properties and horses"
        ),
        inline=False
    )
    
    embed.set_footer(text="Every day is a new adventure. Will you be an outlaw or keep the peace? The choice is yours!")
    await ctx.send(embed=embed)



# Admin command - Only for owner (Your ID: 747474910850318437)
@bot.hybrid_command(name='buyhouse')
async def buy_house(ctx, house_type: str):
    house_type = house_type.lower()
    if house_type not in HOUSES:
        await ctx.send(f"❌ Invalid! Choose: {', '.join(HOUSES.keys())}")
        return
    
    house = HOUSES[house_type]
    user = get_user(ctx.author.id)
    
    if user[1] < house['price']:
        await ctx.send(f"❌ Need ${house['price']}! You have ${user[1]}")
        return
    
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    existing = c.execute("SELECT * FROM properties WHERE user_id=? AND property_type=?", 
                         (ctx.author.id, house_type)).fetchone()
    
    if existing:
        await ctx.send(f"❌ You already own a {house['name']}!")
        conn.close()
        return
    
    update_money(ctx.author.id, -house['price'])
    c.execute("INSERT INTO properties VALUES (?, ?, ?)", 
              (ctx.author.id, house_type, house['name']))
    conn.commit()
    conn.close()
    
    await ctx.send(f"{house['emoji']} Purchased **{house['name']}** for ${house['price']}!\n{house['description']}")

@bot.hybrid_command(name='buyhorse')
async def buy_horse(ctx, horse_type: str):
    horse_type = horse_type.lower()
    if horse_type not in HORSES:
        await ctx.send(f"❌ Invalid! Choose: {', '.join(HORSES.keys())}")
        return
    
    horse = HORSES[horse_type]
    user = get_user(ctx.author.id)
    
    if user[1] < horse['price']:
        await ctx.send(f"❌ Need ${horse['price']}! You have ${user[1]}")
        return
    
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    existing = c.execute("SELECT * FROM horses WHERE user_id=?", (ctx.author.id,)).fetchone()
    
    if existing:
        await ctx.send(f"❌ You already own a horse! Sell it first with !sellhorse")
        conn.close()
        return
    
    update_money(ctx.author.id, -horse['price'])
    c.execute("INSERT INTO horses VALUES (?, ?, ?)", 
              (ctx.author.id, horse_type, horse['name']))
    conn.commit()
    conn.close()
    
    await ctx.send(f"{horse['emoji']} Purchased **{horse['name']}** for ${horse['price']}!\nSpeed: {'⭐' * horse['speed']}\n{horse['description']}")

@bot.hybrid_command(name='sellhorse')
async def sell_horse(ctx):
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    horse = c.execute("SELECT horse_type, horse_name FROM horses WHERE user_id=?",
                      (ctx.author.id,)).fetchone()
    if not horse:
        await ctx.send("❌ You don't own a horse!")
        conn.close()
        return
    sell_price = int(HORSES[horse[0]]['price'] * 0.5)
    c.execute("DELETE FROM horses WHERE user_id=?", (ctx.author.id,))
    conn.commit()
    conn.close()
    update_money(ctx.author.id, sell_price)
    await ctx.send(f"🐴 Sold **{horse[1]}** for **${sell_price}**!")

@bot.hybrid_command(name='property')
async def view_property(ctx, member: discord.Member = None):
    member = member or ctx.author
    
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    
    # Get houses
    houses = c.execute("SELECT property_type, property_name FROM properties WHERE user_id=?", 
                       (member.id,)).fetchall()
    
    # Get horse
    horse = c.execute("SELECT horse_type, horse_name FROM horses WHERE user_id=?", 
                      (member.id,)).fetchone()
    conn.close()
    
    embed = discord.Embed(title=f"🏘️ {member.display_name}'s Property", color=0x8B4513)
    
    if houses:
        house_list = "\n".join([f"{HOUSES[h[0]]['emoji']} **{h[1]}** ({HOUSES[h[0]]['description']})" 
                                for h in houses])
        embed.add_field(name="🏠 Houses", value=house_list, inline=False)
    else:
        embed.add_field(name="🏠 Houses", value="No properties owned", inline=False)
    
    if horse:
        horse_data = HORSES[horse[0]]
        embed.add_field(name="🐴 Horse", 
                       value=f"{horse_data['emoji']} **{horse[1]}**\nSpeed: {'⭐' * horse_data['speed']}\n{horse_data['description']}", 
                       inline=False)
    else:
        embed.add_field(name="🐴 Horse", value="No horse owned", inline=False)
    
    await ctx.send(embed=embed)

@bot.hybrid_command(name='profile')
async def profile(ctx, member: discord.Member = None):
    member = member or ctx.author
    user = get_user(member.id)
    gang_name = GANGS[user[2]]['name'] if user[2] else "None"
    embed = discord.Embed(title=f"🤠 {member.display_name}'s Outlaw Profile", color=0xD4AF37)
    embed.add_field(name="💰 Cash", value=f"${user[1]}", inline=True)
    embed.add_field(name="🎯 Gang", value=gang_name, inline=True)
    embed.add_field(name="🎭 Role", value=user[3] or "None", inline=True)
    embed.add_field(name="⭐ Bounty", value=f"${user[4]}", inline=True)
    embed.add_field(name="👮 Arrests", value=str(user[5]), inline=True)
    await ctx.send(embed=embed)

@bot.hybrid_command(name='leaderboard', aliases=['lb', 'rich'])
async def leaderboard(ctx):
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    rows = c.execute("SELECT user_id, money FROM users ORDER BY money DESC LIMIT 10").fetchall()
    conn.close()
    if not rows:
        await ctx.send("❌ No outlaws yet!")
        return
    medals = ["🥇", "🥈", "🥉"]
    lines = []
    for i, (uid, money) in enumerate(rows):
        member = ctx.guild.get_member(uid) if ctx.guild else None
        name = member.display_name if member else f"User {uid}"
        medal = medals[i] if i < 3 else f"**{i + 1}.**"
        lines.append(f"{medal} {name} — ${money}")
    embed = discord.Embed(title="💰 Frontier Rich List", description="\n".join(lines), color=0xFFD700)
    await ctx.send(embed=embed)

@bot.hybrid_command(name='wanted')
async def wanted(ctx):
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    rows = c.execute("SELECT user_id, bounty FROM users WHERE bounty > 0 ORDER BY bounty DESC LIMIT 10").fetchall()
    conn.close()
    if not rows:
        await ctx.send("⭐ No wanted outlaws — the frontier is peaceful... for now.")
        return
    lines = []
    for i, (uid, bounty) in enumerate(rows, 1):
        member = ctx.guild.get_member(uid) if ctx.guild else None
        name = member.display_name if member else f"User {uid}"
        lines.append(f"**{i}.** 🤠 {name} — **${bounty}** bounty")
    embed = discord.Embed(title="⭐ MOST WANTED", description="\n".join(lines), color=0xFF0000)
    embed.set_footer(text=f"Officers: use {CONFIG['prefix']}arrest to collect!")
    await ctx.send(embed=embed)

# ---------------- Dank Memer-style commands ----------------

@bot.hybrid_command(name='beg')
@commands.cooldown(1, CONFIG["beg_cooldown"], commands.BucketType.user)
async def beg(ctx):
    get_user(ctx.author.id)
    roll = random.random()
    if roll < 0.60:
        amount = random.randint(10, 100)
        update_money(ctx.author.id, amount)
        giver = random.choice([
            "a kind stranger tossed you", "an old prospector shared",
            "a saloon dancer slipped you", "a traveling merchant gave you",
        ])
        await ctx.send(f"🤲 {giver} **${amount}**!")
    elif roll < 0.80:
        await ctx.send("🤲 Nobody spared a dime... tough times.")
    elif roll < 0.90:
        loss = random.randint(20, 50)
        update_money(ctx.author.id, -loss)
        await ctx.send(f"🤲 A pickpocket robbed YOU for **${loss}** while you were begging!")
    else:
        amount = random.randint(150, 300)
        update_money(ctx.author.id, amount)
        await ctx.send(f"🤲 A rich cattle baron took pity and handed you **${amount}**!")

@bot.hybrid_command(name='daily')
async def daily(ctx):
    user = get_user(ctx.author.id)
    now = int(time.time())
    last = user[7] or 0
    if now - last < 86400:
        left = (86400 - (now - last)) // 3600
        await ctx.send(f"⏳ You already claimed today! Come back in ~{left}h.")
        return
    streak = user[8] + 1 if now - last < 172800 else 1
    reward = 500 + min(streak - 1, 6) * 100  # $500 day 1 → $1100 day 7, caps there
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    c.execute("UPDATE users SET last_daily=?, daily_streak=?, money=money+? WHERE user_id=?",
              (now, streak, reward, ctx.author.id))
    conn.commit()
    conn.close()
    await ctx.send(f"🎁 Daily reward: **${reward}**! (Day {streak} streak 🔥)")

@bot.hybrid_command(name='crime')
@commands.cooldown(1, CONFIG["crime_cooldown"], commands.BucketType.user)
async def crime(ctx):
    get_user(ctx.author.id)
    desc, lo, hi, rate = random.choice(CRIMES)
    if random.random() < rate:
        payout = random.randint(lo, hi)
        bounty = max(25, payout // 4)
        update_money(ctx.author.id, payout)
        add_bounty(ctx.author.id, bounty)
        await ctx.send(f"🔫 You {desc} and got away with **${payout}**! (+${bounty} bounty)")
    else:
        add_bounty(ctx.author.id, 75)
        await ctx.send(f"🚨 You tried to {desc} but the sheriff was waiting! (+$75 bounty)")

@bot.hybrid_command(name='gamble')
@commands.cooldown(1, CONFIG["gamble_cooldown"], commands.BucketType.user)
async def gamble(ctx, amount: int):
    if amount < 1:
        await ctx.send("❌ Bet must be at least $1!")
        return
    user = get_user(ctx.author.id)
    if user[1] < amount:
        await ctx.send(f"❌ You only have ${user[1]} in your wallet!")
        return
    if random.random() < CONFIG["gamble_win_rate"]:
        update_money(ctx.author.id, amount)
        await ctx.send(f"🎲 **WINNER!** +${amount}")
    else:
        update_money(ctx.author.id, -amount)
        await ctx.send(f"🎲 Snake eyes... lost **${amount}**.")

@bot.hybrid_command(name='slots')
@commands.cooldown(1, CONFIG["slots_cooldown"], commands.BucketType.user)
async def slots(ctx, amount: int):
    if amount < 1:
        await ctx.send("❌ Bet must be at least $1!")
        return
    user = get_user(ctx.author.id)
    if user[1] < amount:
        await ctx.send(f"❌ You only have ${user[1]} in your wallet!")
        return
    faces = ["🍒", "⭐", "🔔", "💰", "🤠"]
    reels = [random.choice(faces) for _ in range(3)]
    shown = " | ".join(reels)
    if reels[0] == reels[1] == reels[2]:
        win = amount * 4
        update_money(ctx.author.id, win)
        await ctx.send(f"🎰 {shown}\n**JACKPOT!** +${win}")
    elif reels[0] == reels[1] or reels[1] == reels[2] or reels[0] == reels[2]:
        update_money(ctx.author.id, amount)
        await ctx.send(f"🎰 {shown}\nPair! +${amount}")
    else:
        update_money(ctx.author.id, -amount)
        await ctx.send(f"🎰 {shown}\nNo luck — lost **${amount}**.")

@bot.hybrid_command(name='deposit')
async def deposit(ctx, amount: str):
    user = get_user(ctx.author.id)
    if amount.lower() == "all":
        amt = user[1]
    else:
        try:
            amt = int(amount)
        except ValueError:
            await ctx.send("❌ Use a number or `all`!")
            return
        if amt < 1:
            await ctx.send("❌ Amount must be at least $1!")
            return
    if amt == 0:
        await ctx.send("❌ Your wallet is empty!")
        return
    if user[1] < amt:
        await ctx.send(f"❌ You only have ${user[1]} in your wallet!")
        return
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    c.execute("UPDATE users SET money = money - ?, bank = bank + ? WHERE user_id = ?",
              (amt, amt, ctx.author.id))
    conn.commit()
    conn.close()
    await ctx.send(f"🏦 Deposited **${amt}**. Safe from robberies!")

@bot.hybrid_command(name='withdraw')
async def withdraw(ctx, amount: str):
    user = get_user(ctx.author.id)
    if amount.lower() == "all":
        amt = user[6]
    else:
        try:
            amt = int(amount)
        except ValueError:
            await ctx.send("❌ Use a number or `all`!")
            return
        if amt < 1:
            await ctx.send("❌ Amount must be at least $1!")
            return
    if amt == 0:
        await ctx.send("❌ Your bank is empty!")
        return
    if user[6] < amt:
        await ctx.send(f"❌ You only have ${user[6]} in the bank!")
        return
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    c.execute("UPDATE users SET bank = bank - ?, money = money + ? WHERE user_id = ?",
              (amt, amt, ctx.author.id))
    conn.commit()
    conn.close()
    await ctx.send(f"🏦 Withdrew **${amt}** to your wallet.")

@bot.hybrid_command(name='bank')
async def bank_info(ctx, member: discord.Member = None):
    member = member or ctx.author
    user = get_user(member.id)
    embed = discord.Embed(title=f"🏦 {member.display_name}'s Bank", color=0x00AA00)
    embed.add_field(name="💵 Wallet", value=f"${user[1]}", inline=True)
    embed.add_field(name="🏦 Bank", value=f"${user[6]}", inline=True)
    embed.add_field(name="💎 Total", value=f"${user[1] + user[6]}", inline=True)
    await ctx.send(embed=embed)

@bot.hybrid_command(name='give', aliases=['share', 'pay'])
async def give(ctx, member: discord.Member, amount: int):
    if member.bot or member == ctx.author:
        await ctx.send("❌ You can't give money to them!")
        return
    if amount < 1:
        await ctx.send("❌ Amount must be at least $1!")
        return
    user = get_user(ctx.author.id)
    if user[1] < amount:
        await ctx.send(f"❌ You only have ${user[1]} in your wallet!")
        return
    get_user(member.id)
    update_money(ctx.author.id, -amount)
    update_money(member.id, amount)
    await ctx.send(f"💸 {ctx.author.display_name} gave **${amount}** to {member.display_name}!")

@bot.hybrid_command(name='shop')
async def shop(ctx):
    embed = discord.Embed(title="🏪 Frontier General Store", color=0x8B4513)
    for key, item in SHOP_ITEMS.items():
        embed.add_field(
            name=f"{item['emoji']} {item['name']} — ${item['price']}",
            value=f"`{CONFIG['prefix']}buy {key}`\n{item['description']}",
            inline=False,
        )
    await ctx.send(embed=embed)

@bot.hybrid_command(name='buy')
async def buy_item(ctx, item_type: str):
    item_type = item_type.lower()
    if item_type not in SHOP_ITEMS:
        await ctx.send(f"❌ Choose: {', '.join(SHOP_ITEMS.keys())}")
        return
    item = SHOP_ITEMS[item_type]
    user = get_user(ctx.author.id)
    if user[1] < item['price']:
        await ctx.send(f"❌ Need ${item['price']}! You have ${user[1]}.")
        return
    update_money(ctx.author.id, -item['price'])
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    c.execute("INSERT INTO items VALUES (?, ?, ?) ON CONFLICT(user_id, item_type) DO UPDATE SET quantity = quantity + 1",
              (ctx.author.id, item_type))
    conn.commit()
    conn.close()
    await ctx.send(f"{item['emoji']} Bought **{item['name']}** for ${item['price']}!")

@bot.hybrid_command(name='use')
async def use_item(ctx, item_type: str):
    item_type = item_type.lower()
    if item_type not in SHOP_ITEMS:
        await ctx.send(f"❌ Choose: {', '.join(SHOP_ITEMS.keys())}")
        return
    if item_type == "padlock":
        await ctx.send("🔒 Padlocks work automatically — no need to use one!")
        return
    user = get_user(ctx.author.id)
    conn = sqlite3.connect('mira_bot.db')
    c = conn.cursor()
    row = c.execute("SELECT quantity FROM items WHERE user_id=? AND item_type=?",
                    (ctx.author.id, item_type)).fetchone()
    if not row or row[0] < 1:
        await ctx.send(f"❌ You don't own a {SHOP_ITEMS[item_type]['name']}! Check `{CONFIG['prefix']}shop`.")
        conn.close()
        return
    if item_type == "bounty_wash":
        cleared = min(500, user[4])
        if cleared <= 0:
            await ctx.send("❌ You have no bounty to wash!")
            conn.close()
            return
        c.execute("UPDATE users SET bounty = bounty - ? WHERE user_id = ?", (cleared, ctx.author.id))
        msg = f"🧹 Washed **${cleared}** of bounty!"
    elif item_type == "lawyer":
        cleared = user[4]
        if cleared <= 0:
            await ctx.send("❌ You have no bounty — save your money!")
            conn.close()
            return
        c.execute("UPDATE users SET bounty = 0 WHERE user_id = ?", (ctx.author.id,))
        msg = f"⚖️ Your lawyer cleared your entire **${cleared}** bounty!"
    c.execute("UPDATE items SET quantity = quantity - 1 WHERE user_id=? AND item_type=?",
              (ctx.author.id, item_type))
    conn.commit()
    conn.close()
    await ctx.send(msg)
# Admin command - Only for owner (Your ID: 747474910850318437)
@bot.hybrid_command(name='addmoney')
async def add_money_admin(ctx, member: discord.Member = None, amount: int = None):
    """Admin only command to add money to users"""
   
    # Check if user is the bot owner
    if ctx.author.id != 747474910850318437:
        await ctx.send("❌ You don't have permission to use this command!")
        return
    
    # If no member specified, add to self
    if member is None:
        if amount is None:
            await ctx.send("❌ Usage: !addmoney [amount] or !addmoney [@member] [amount]")
            return
        update_money(ctx.author.id, amount)
        await ctx.send(f"💰 Added **${amount}** to your account!")
    else:
        if amount is None:
            await ctx.send("❌ Please specify an amount: !addmoney [@member] [amount]")
            return
        update_money(member.id, amount)
        await ctx.send(f"💰 Added **${amount}** to {member.mention}'s account!")

def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')


def pause(msg="Press Enter to continue..."):
    try:
        input(msg)
    except EOFError:
        pass


def show_splash():
    """Screen 1: pure splash, no stats."""
    clear_screen()
    print()
    print("=" * 64)
    print()
    print("  ███╗   ███╗██╗██████╗  █████╗ ")
    print("  ████╗ ████║██║██╔══██╗██╔══██╗")
    print("  ██╔████╔██║██║██████╔╝███████║")
    print("  ██║╚██╔╝██║██║██╔══██╗██╔══██║")
    print("  ██║ ╚═╝ ██║██║██║  ██║██║  ██║")
    print("  ╚═╝     ╚═╝╚═╝╚═╝  ╚═╝╚═╝  ╚═╝")
    print()
    print("           🤠  WILD WEST DISCORD BOT  🤠")
    print()
    print("=" * 64)
    print()
    pause()


def show_stats():
    """Screen 2: live stats dashboard."""
    clear_screen()
    print()
    print("  📊 MIRA BOT — STATS")
    print("  " + "-" * 40)
    print(f"  • Commands loaded : {len(bot.commands)}")
    print(f"  • Gangs           : {len(GANGS)} ({', '.join(GANGS)})")
    print(f"  • Heist questions : {len(HEIST_QUESTIONS)}")
    print(f"  • Crimes          : {len(CRIMES)}")
    print(f"  • Shop items      : {len(SHOP_ITEMS)}")
    print(f"  • Jobs            : 7")
    print(f"  • Database        : mira_bot.db ✓")
    print(f"  • discord.py      : v{discord.__version__}")
    g_on = CONFIG.get("gemini_enabled") and HAS_GENAI and os.getenv("GEMINI_API_KEY")
    print(f"  • Gemini AI       : {'✅ enabled' if g_on else '❌ disabled'}")
    print()
    pause()


def show_settings():
    """Screen 3: view and edit settings."""
    while True:
        clear_screen()
        print()
        print("  ⚙️  MIRA BOT — SETTINGS")
        print("  " + "-" * 40)
        print(f"  1. Command prefix   : {CONFIG['prefix']}")
        print(f"  2. Starting money   : ${CONFIG['starting_money']}")
        print(f"  3. Work cooldown    : {CONFIG['work_cooldown']}s")
        print(f"  4. Rob cooldown     : {CONFIG['rob_cooldown']}s")
        print(f"  5. Beg cooldown     : {CONFIG['beg_cooldown']}s")
        print(f"  6. Crime cooldown   : {CONFIG['crime_cooldown']}s")
        print(f"  7. Gemini AI        : {'ON 🟢' if CONFIG.get('gemini_enabled') else 'OFF 🔴'}")
        print(f"  8. Done")
        print()
        try:
            choice = input("  Pick a number to change it (or 8 to continue): ").strip()
        except EOFError:
            return False
        if choice == "8" or choice == "":
            return False
        if choice == "1":
            try:
                v = input(f"  New prefix (current: {CONFIG['prefix']}): ").strip()
            except EOFError:
                continue
            if v:
                CONFIG["prefix"] = v
        elif choice == "2":
            try:
                v = input(f"  New starting money (current: {CONFIG['starting_money']}): ").strip()
            except EOFError:
                continue
            if v.isdigit() and int(v) >= 0:
                CONFIG["starting_money"] = int(v)
            elif v:
                print("  ❌ Must be a number!"); pause(); continue
        elif choice in ("3", "4", "5", "6"):
            key = {"3": "work_cooldown", "4": "rob_cooldown", "5": "beg_cooldown", "6": "crime_cooldown"}[choice]
            try:
                v = input(f"  New cooldown in seconds (current: {CONFIG[key]}): ").strip()
            except EOFError:
                continue
            if v.isdigit() and int(v) >= 0:
                CONFIG[key] = int(v)
            elif v:
                print("  ❌ Must be a number!"); pause(); continue
        elif choice == "7":
            CONFIG["gemini_enabled"] = not CONFIG.get("gemini_enabled")
            state = "ON 🟢" if CONFIG["gemini_enabled"] else "OFF 🔴"
            print(f"  Gemini AI is now {state}")
            if CONFIG["gemini_enabled"]:
                print("  (Needs a GEMINI_API_KEY in .env to actually chat!)")
        else:
            print("  ❌ Pick 1-8!"); pause(); continue
        save_config()
        print("  ✅ Saved!")
        pause()
        return True  # changed something → offer restart


if __name__ == '__main__':
    load_dotenv()
    show_splash()    # Screen 1: pure splash
    show_stats()     # Screen 2: stats dashboard
    if show_settings():  # Screen 3: settings (True = something changed)
        try:
            again = input("\n  Restart now to apply changes? (Y/n): ").strip().lower()
        except EOFError:
            again = "n"
        if again in ("", "y", "yes"):
            print("  🔄 Restarting...\n")
            os.execv(sys.executable, [sys.executable] + sys.argv)
    clear_screen()
    TOKEN = os.getenv('DISCORD_TOKEN')
    if not TOKEN:
        print("🔑 No Discord token found.\n")
        print("Get one at: https://discord.com/developers/applications")
        print("→ your app → Bot → Reset Token → copy it\n")
        try:
            TOKEN = input("Paste your Discord bot token here (or press Enter to quit): ").strip()
        except EOFError:
            TOKEN = ""
        if not TOKEN:
            print("\nNo token provided. See you on the frontier, partner! 🤠")
            raise SystemExit(1)
        try:
            save = input("Save this token to .env for next time? (Y/n): ").strip().lower()
        except EOFError:
            save = "n"
        if save in ("", "y", "yes"):
            with open(".env", "w") as f:
                f.write(f"DISCORD_TOKEN={TOKEN}\n")
            print("✅ Token saved to .env — you won't be asked again.\n")
    print("🤠 Saddling up... connecting to Discord.\n")
    try:
        bot.run(TOKEN)
    except discord.errors.PrivilegedIntentsRequired:
        print('\n❌ PRIVILEGED INTENTS NOT ENABLED!')
        print('Go to https://discord.com/developers/applications')
        print('→ your app → Bot → turn ON "MESSAGE CONTENT INTENT"')
        print('and "SERVER MEMBERS INTENT", then restart the bot.')
    except discord.errors.LoginFailure:
        print('\n❌ Invalid Discord token! Double-check your DISCORD_TOKEN.')
