"""Regenerable private playback copies. Originals remain immutable.
One bounded background conversion at a time; never hold a database transaction.
"""
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time

_lock = threading.Lock()
_running = set()
_failed = {}
_slots = threading.BoundedSemaphore(1)


def executable():
    configured = os.environ.get('AFTER_SALES_FFMPEG')
    if configured: return configured
    found = shutil.which('ffmpeg')
    if found: return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return None


def output_path(source, format="mp4"):
    return source.parent / '.playback-v1' / (source.name + '.' + format)


def convert(source, target, binary):
    target.parent.mkdir(mode=0o750, parents=True, exist_ok=True)
    partial = target.with_name(target.stem+'.part'+target.suffix)
    webm = target.suffix == '.webm'
    encoding = (['-c:v','libvpx-vp9','-pix_fmt','yuv420p','-b:v','0','-crf','32','-deadline','realtime','-cpu-used','6','-threads','2','-c:a','libopus','-b:a','96k','-ac','2'] if webm else ['-c:v','libx264','-profile:v','main','-pix_fmt','yuv420p','-color_range','tv','-preset','fast','-crf','23','-threads','2','-c:a','aac','-b:a','128k','-ac','2','-movflags','+faststart'])
    try:
        subprocess.run([binary, '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
            '-protocol_whitelist', 'file,pipe', '-i', str(source),
            '-map', '0:v:0', '-map', '0:a:0?', '-sn', '-dn',
            '-vf', "scale=w='min(1920,iw)':h='min(1920,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2:out_range=tv,setsar=1",
            *encoding,
            '-map_metadata', '-1', str(partial)], check=True, stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE, timeout=900)
        if not partial.stat().st_size: raise ValueError('empty playback copy')
        os.chmod(partial, 0o640)
        if source.is_file(): partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def prepare(source, format="mp4"):
    if format not in ("mp4", "webm"): raise ValueError("不支持的视频播放格式")
    source = Path(source).resolve()
    target = output_path(source, format)
    if target.is_file() and not target.is_symlink(): return target, ''
    binary = executable()
    if not binary: return None, '服务器尚未安装视频转换工具，请联系管理员完成更新'
    key = str(target)
    with _lock:
        if key in _failed and time.monotonic() - _failed[key] < 60:
            return None, '视频兼容转换失败，请稍后重新加载或下载原文件'
        if key in _running: return None, ''
        # Saturation is retried by the viewer, without an unbounded work queue.
        if not _slots.acquire(blocking=False): return None, ''
        _running.add(key)
    def work():
        try:
            convert(source, target, binary)
        except Exception:
            with _lock: _failed[key] = time.monotonic()
        finally:
            with _lock:
                _running.discard(key)
                for old, at in list(_failed.items()):
                    if time.monotonic()-at >= 60: _failed.pop(old, None)
            _slots.release()
    threading.Thread(target=work, daemon=True, name='video-compat').start()
    return None, ''
