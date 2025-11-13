#!/usr/bin/env python3
import os
import asyncio
import logging
from pathlib import Path
from collections import namedtuple
from typing import Optional

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError

logging.basicConfig(level=logging.INFO, format='%(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Config
TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN', '')
GOOGLE_CLIENT_SECRETS = 'client_secrets.json'
GOOGLE_CREDENTIALS = 'youtube_credentials.json'
SCOPES = ['https://www.googleapis.com/auth/youtube.upload']
DOWNLOAD_DIR = Path('downloads')
DOWNLOAD_DIR.mkdir(exist_ok=True)

# Queue and service
video_queue = asyncio.Queue()
youtube_service = None
UploadTask = namedtuple('UploadTask', ['file_path', 'title', 'description', 'is_short', 'status_msg', 'chat_id'])

def get_youtube_service():
    global youtube_service
    if youtube_service:
        return youtube_service
    
    creds = None
    if os.path.exists(GOOGLE_CREDENTIALS):
        try:
            creds = Credentials.from_authorized_user_file(GOOGLE_CREDENTIALS, SCOPES)
        except:
            creds = None
    
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except:
                creds = None
        
        if not creds:
            if not os.path.exists(GOOGLE_CLIENT_SECRETS):
                raise FileNotFoundError(f"{GOOGLE_CLIENT_SECRETS} not found!")
            flow = InstalledAppFlow.from_client_secrets_file(GOOGLE_CLIENT_SECRETS, SCOPES)
            creds = flow.run_local_server(port=0)
        
        with open(GOOGLE_CREDENTIALS, 'w') as f:
            f.write(creds.to_json())
    
    youtube_service = build('youtube', 'v3', credentials=creds)
    return youtube_service

def is_short_video(duration: int, width: int, height: int) -> bool:
    """Detect if video is a YouTube Short (vertical, <60s)"""
    is_vertical = height > width if width and height else False
    is_short_duration = duration and duration <= 60
    return is_vertical and is_short_duration

async def upload_to_youtube(task: UploadTask) -> Optional[str]:
    try:
        service = get_youtube_service()
        body = {
            'snippet': {
                'title': task.title[:100],
                'description': task.description,
                'categoryId': '22'
            },
            'status': {
                'privacyStatus': 'public',
                'selfDeclaredMadeForKids': False
            }
        }
        
        # Add #Shorts tag if it's a short
        if task.is_short:
            body['snippet']['tags'] = ['shorts']
            body['snippet']['description'] = f"#Shorts\n\n{task.description}"
        
        media = MediaFileUpload(str(task.file_path), chunksize=-1, resumable=True, mimetype='video/*')
        insert_request = service.videos().insert(part=','.join(body.keys()), body=body, media_body=media)
        
        retry = 0
        while True:
            try:
                status, response = insert_request.next_chunk()
                if response and 'id' in response:
                    return response['id']
                if status:
                    progress = int(status.progress() * 100)
                    await task.status_msg.edit_text(f"⬆️ Uploading... {progress}%")
            except HttpError as e:
                if e.resp.status in [500, 502, 503, 504] and retry < 10:
                    retry += 1
                    await asyncio.sleep(2 ** retry)
                else:
                    logger.error(f"Upload error: {e}")
                    return None
            except Exception as e:
                logger.error(f"Upload error: {e}")
                return None
    except Exception as e:
        logger.error(f"Upload failed: {e}")
        return None

async def process_queue():
    """Process videos from queue"""
    while True:
        try:
            task = await video_queue.get()
            logger.info(f"Processing: {task.title} ({'Short' if task.is_short else 'Video'})")
            
            await task.status_msg.edit_text(f"⬆️ Uploading {task.title[:30]}...")
            
            video_id = await upload_to_youtube(task)
            
            try:
                task.file_path.unlink()
            except:
                pass
            
            if video_id:
                url = f"https://www.youtube.com/watch?v={video_id}"
                await task.status_msg.edit_text(f"✅ {'Short' if task.is_short else 'Video'} uploaded!\n🔗 {url}")
            else:
                await task.status_msg.edit_text("❌ Upload failed")
            
            video_queue.task_done()
        except Exception as e:
            logger.error(f"Queue error: {e}")
            await asyncio.sleep(5)

async def handle_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        message = update.message
        video = message.video
        
        # Check if it's a document video
        if not video and message.document:
            if message.document.mime_type and 'video' in message.document.mime_type:
                video = message.document
        
        if not video:
            await message.reply_text("Send a video file")
            return
        
        status_msg = await message.reply_text("📥 Downloading...")
        
        file_id = video.file_id
        file_name = getattr(video, 'file_name', None) or getattr(video, 'file_unique_id', file_id)
        ext = file_name.split('.')[-1] if '.' in file_name else 'mp4'
        file_path = DOWNLOAD_DIR / f"{file_id}.{ext}"
        
        file = await context.bot.get_file(file_id)
        await file.download_to_drive(file_path)
        
        # Get metadata from Telegram video object
        duration = getattr(video, 'duration', None)
        width = getattr(video, 'width', None)
        height = getattr(video, 'height', None)
        
        # Detect if short (vertical and <60s)
        is_short = is_short_video(duration, width, height) if (duration and width and height) else False
        
        # Get title from caption, fallback to filename or default
        if message.caption and message.caption.strip():
            title = message.caption.strip()
        elif file_name and file_name != file_id:
            title = Path(file_name).stem
        else:
            title = f"Video {file_id[:8]}"
        
        description = "Uploaded from Telegram"
        if is_short:
            description += "\n#Shorts"
        
        queue_size = video_queue.qsize()
        await status_msg.edit_text(f"📤 {'Short' if is_short else 'Video'} queued ({queue_size + 1} waiting)")
        
        task = UploadTask(file_path, title, description, is_short, status_msg, message.chat_id)
        await video_queue.put(task)
        
    except Exception as e:
        logger.error(f"Error: {e}")
        try:
            await message.reply_text(f"❌ Error: {str(e)}")
        except:
            pass

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🤖 Send videos to upload to YouTube\n\nVideos <60s & vertical = Shorts\nOthers = Regular videos")

async def post_init(app: Application) -> None:
    """Start queue processor when app starts"""
    asyncio.create_task(process_queue())

def main():
    if not TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN not set!")
        return
    
    try:
        get_youtube_service()
    except Exception as e:
        logger.error(f"YouTube auth failed: {e}")
        return
    
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(MessageHandler(filters.VIDEO | filters.Document.VIDEO, handle_video))
    
    logger.info("Bot started")
    app.run_polling()

if __name__ == '__main__':
    main()
