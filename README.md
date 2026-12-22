# 🤠 Mira — Wild West Discord Bot

Mira is a Wild West-themed Discord economy/RPG bot. Join a gang, rob banks, trade
contraband, gamble, buy horses and houses, dodge the law, and build your frontier
fortune. Mira also has an optional AI chat mode powered by Google Gemini.

## Setup

**Requirements:** Python 3.10+, `discord.py`, `python-dotenv`
(`google-genai` only if you want the AI chat feature)

```bash
pip install discord.py python-dotenv
# optional: pip install google-genai
```

1. Create a bot at [discord.com/developers/applications](https://discord.com/developers/applications)
   → your app → **Bot** → turn ON **Message Content Intent** and
   **Server Members Intent** (the bot tells you if you forgot).
2. Copy the bot token (Bot → Reset Token).
3. Create a `.env` file in the same folder as `main.py`:
   ```
   DISCORD_TOKEN=your_token_here
   ```
   (No `.env`? The bot will just ask you for the token on startup and can save it
   for you. Never share your token — `DISCORD_TOKEN` lives in `.env`, never in the repo.)
4. Run it:
   ```bash
   python main.py
   ```

On startup you'll walk through three screens: **splash → stats → settings**.
In settings you can change the command prefix (default `!`), starting money,
cooldowns, and the Gemini AI toggle. Everything saves to `bot_config.json`.
Player data lives in `mira_bot.db` (SQLite — it migrates itself when updated).

## Commands (default prefix `!`)

| Category | Commands |
|---|---|
| 🚀 Getting started | `!joingang [daltons\|wildbunch\|josie\|officers\|bankers]` · `!leavegang` · `!ganginfo` · `!profile` |
| 💰 Economy | `!balance` · `!work` (1m cooldown) · `!makedrug [opium\|whiskey\|tobacco] [amount]` · `!selldrug [type] [amount]` · `!inventory` · `!shop` · `!buy [item]` · `!use [item]` |
| 🏦 Actions | `!heist` (gang bank robbery — answer the trivia to crack the vault) · `!rob [@member]` · `!duel [@member] [amount]` · `!arrest [@member]` (Officers only — collects bounties) |
| 🎰 Grind & gamble | `!beg` · `!daily` (streaks pay more) · `!crime` (5m cooldown, big risk/reward) · `!gamble [amount]` · `!slots [amount]` · `!deposit [amount\|all]` · `!withdraw [amount\|all]` · `!bank` · `!give [@member] [amount]` |
| 🏠 Property | `!buyhouse [tent\|cabin\|ranch\|saloon\|manor]` · `!buyhorse [mare\|mustang\|thoroughbred\|warhorse\|arabian]` · `!sellhorse` (50% back) · `!property` |
| ⭐ Bounty system | Crimes, robberies, heists and contraband dealing raise your bounty. Officers can `!arrest` wanted players — clearing the bounty, fining 20% of their cash, and earning a reward. `!wanted` shows the most wanted. Shop items: padlock (blocks one robbery), bounty wash (clears $500 bounty), lawyer (clears all bounty). |
| 📊 Social | `!leaderboard` (richest) · `!wanted` (most wanted) · `!assignrole [@member] [role]` (Leader only: Leader, Planner, Muscle, Robber, Horse Manager, Town Drunk, Weapons Master, Medic) |

All commands also work as Discord **slash commands** (`/joingang`, `/work`, …).

## 🧠 AI chat with Mira (optional)

`!mira <message>` — chat with Mira in-character as a frontier gal. Off by default.

1. Get a free key at [aistudio.google.com](https://aistudio.google.com) and add it to `.env`:
   ```
   GEMINI_API_KEY=your_key_here
   ```
2. Turn Gemini **ON** in the bot's startup settings screen (option 7).
3. Chat: `!mira howdy there`

## Hosting

Mira is host-agnostic — anything that can run `python main.py` works:
a PC, a VPS, or a platform like Railway/Render/Replit.
The only things the host needs are the `DISCORD_TOKEN` (and optionally
`GEMINI_API_KEY`) set as environment variables, plus `mira_bot.db` /
`bot_config.json` persisted if you want data to survive restarts.
