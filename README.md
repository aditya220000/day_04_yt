# Telegram to YouTube Uploader Bot

Streamlined Python bot that automatically uploads videos from Telegram to YouTube with queue support and automatic Shorts detection.

## Features

- ✅ **Queue System** - Process multiple videos sequentially
- ✅ **Auto Shorts Detection** - Videos <60s & vertical = YouTube Shorts
- ✅ **Public Uploads** - All videos upload as public
- ✅ **Caption as Title** - Uses Telegram caption as video title
- ✅ **Smart Processing** - Handles both video files and document videos

## Quick Setup

1. **Install dependencies:**
```bash
pip install -r requirements.txt
```

2. **Set Telegram token:**
```bash
export TELEGRAM_BOT_TOKEN='your_token'
```
Or create `.env` file:
```
TELEGRAM_BOT_TOKEN=your_token
```

3. **Add Google credentials:**
   - Place `client_secrets.json` in project directory
   - First run will open browser for OAuth

4. **Run:**
```bash
python telegram_youtube_uploader.py
```

## Usage

1. Send video to your Telegram bot
2. Add caption (optional) - becomes video title
3. Bot queues and processes automatically
4. Receive YouTube URL when done

## How It Works

- **Shorts Detection:** Videos that are vertical (height > width) AND under 60 seconds are uploaded as YouTube Shorts
- **Queue System:** Multiple videos can be sent; they process one at a time
- **Title Priority:** Caption → Filename → Auto-generated
- **Privacy:** All videos upload as **public**

## Files

- `telegram_youtube_uploader.py` - Main script (232 lines)
- `requirements.txt` - Dependencies
- `client_secrets.json` - Google API credentials
- `youtube_credentials.json` - Auto-generated OAuth tokens
- `downloads/` - Temporary video storage

## Requirements

- Python 3.7+
- Telegram Bot Token
- Google API v3 credentials
- YouTube Data API v3 enabled
