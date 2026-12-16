"""Per-user loopback entry. The exported page holds only a public verification key."""
import ctypes
import hashlib
import hmac
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import threading
import time

import _common as C
import desk_workspace as D

RUN = r'Software\Microsoft\Windows\CurrentVersion\Run'
NAME = 'LabfolioConnector'


def desktop():
    if sys.platform == 'darwin':
        return Path.home()/'Desktop'
    buf = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None,16,None,0,buf):
        raise C.SkillError('不能定位桌面')
    return Path(buf.value)


def destination(desk):
    cfg = desk.cfg
    if cfg.get('customDir'):
        return Path(cfg['dir'])
    if sys.platform == 'darwin':
        return desktop()
    places = [desktop()]
    if cfg.get('verifiedPage') and owned(desk,Path(cfg['verifiedPage'])):
        return Path(cfg['verifiedPage']).parent
    for name in ('OneDrive','OneDriveConsumer','OneDriveCommercial'):
        root = os.getenv(name)
        if root:
            places.extend(Path(root)/folder for folder in ('桌面','Desktop'))
    for folder in places:
        if (folder/'实验工作台.html').is_file() and owned(desk,folder/'实验工作台.html'):
            return folder
    old = Path(cfg['dir'])
    if (old/'实验工作台.html').is_file():
        return old
    return places[0]


def owned(desk,path):
    import json
    try:
        text = path.read_text(encoding='utf8')
        if not text.startswith('<!DOCTYPE html><!-- labfolio:1 -->'):
            return False
        data = json.JSONDecoder().raw_decode(text.split('const SNAPSHOT=',1)[1])[0]
        ids = {p['id'] for p in data['projects']}
        return data['mode']=='offline' and (not ids or bool(ids.intersection(desk.cfg['roots'])) or
            str(path)==desk.cfg.get('verifiedPage'))
    except (KeyError,IndexError,TypeError,ValueError,OSError):
        return False


def rsa(home, nonce=''):
    if sys.platform == 'darwin':
        import desk_macos
        return desk_macos.rsa(home, nonce)
    # The private key is kept in the current Windows user's cryptographic provider.
    script = """
$ErrorActionPreference='Stop'
$p=New-Object System.Security.Cryptography.CspParameters
$p.KeyContainerName=$env:LAB_CONTAINER
$r=New-Object System.Security.Cryptography.RSACryptoServiceProvider(2048,$p)
if ($env:LAB_NONCE) {
 [Convert]::ToBase64String($r.SignData([Text.Encoding]::ASCII.GetBytes($env:LAB_NONCE),'SHA256'))
} else {
 [Convert]::ToBase64String($r.ExportParameters($false).Modulus)
}
$r.Dispose()
"""
    exe=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    container='Labfolio-'+C.sha256_text(str(home))[:24]
    return subprocess.check_output([str(exe),'-NoProfile','-NonInteractive','-Command',script],
        creationflags=subprocess.CREATE_NO_WINDOW,timeout=8,
        env=dict(os.environ,LAB_CONTAINER=container,LAB_NONCE=nonce)).decode().strip()


def configure(desk,mode):
    if sys.platform == 'darwin':
        import desk_macos
        return desk_macos.configure(desk,mode)
    import winreg
    file=desk.home/'connector.json'
    info=D.read(file,{})
    if mode=='disable' or mode=='remove':
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,RUN) as key:
            try:
                if winreg.QueryValueEx(key,NAME)[0]==info.get('command'):
                    winreg.DeleteValue(key,NAME)
            except FileNotFoundError:
                pass
        D.save(file,dict(disabled=True) if mode=='remove' else dict(info,disabled=True))
        return
    if not info.get('port'):
        with socket.socket() as probe:
            probe.bind(('127.0.0.1',0))
            port=probe.getsockname()[1]
        info=dict(port=port,public=rsa(desk.home),clients=[])
    args=[str(Path(sys.executable).with_name('pythonw.exe')),'-E','-s','-B',
          str(Path(__file__).with_name('workbench.py').resolve()),'listen']
    command=subprocess.list2cmdline(args)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,RUN) as key:
        winreg.SetValueEx(key,NAME,0,winreg.REG_SZ,command)
    info.update(disabled=False,command=command)
    D.save(file,info)
    subprocess.Popen(args,creationflags=subprocess.CREATE_NO_WINDOW)


def prepare(desk):
    if not desk.isolated and sys.platform == 'darwin':
        import desk_macos
        return desk_macos.prepare(desk)
    if desk.isolated or os.name!='nt':
        return
    file=desk.home/'connector.json'
    if not file.exists():
        answer=ctypes.windll.user32.MessageBoxW(None,
            '允许当前用户登录时启动本机连接组件，以便双击 HTML 打开工作台？可在工作台设置中停用或移除。','实验工作台',0x24)
        if answer==6:
            try:
                configure(desk,'enable')
            except (OSError,subprocess.SubprocessError) as exc:
                ctypes.windll.user32.MessageBoxW(None,'未能启用登录连接，HTML 仅显示摘要。'+str(exc),'实验工作台',0x30)
        else:
            D.save(file,dict(disabled=True))


def allow_pair(code):
    message='仅当本机浏览器显示相同配对码 '+code+' 时允许。授权此浏览器读写登记项目及使用助手。'
    if sys.platform == 'darwin':
        import desk_macos
        return desk_macos.confirm(message)
    return ctypes.windll.user32.MessageBoxW(None,message,'实验工作台',0x40034)==6


class Broker:
    def __init__(self,home):
        self.file=home/'connector.json'
        self.info=D.read(self.file)
        self.port=self.info['port']
        self.lock=threading.Lock()
        self.challenges={}
        self.sessions={}
        self.last=0
        self.workspace=None

    def challenge(self,nonce):
        if not re.fullmatch('[a-f0-9]{32}',nonce):
            return {}
        with self.lock:
            if time.monotonic()-self.last<0.25:
                return {}
            self.last=time.monotonic()
            try:
                return dict(signature=rsa(self.file.parent,nonce))
            except (OSError, C.SkillError, subprocess.SubprocessError):
                return {}

    def login(self,data,desk):
        now=time.monotonic()
        with self.lock:
            self.challenges={k:v for k,v in self.challenges.items() if v>now}
            if not data:
                nonce=secrets.token_hex(32)
                self.challenges[nonce]=now+30
                return dict(nonce=nonce)
            nonce=data['nonce']
            if not self.challenges.pop(nonce,None):
                return {}
            info=D.read(self.file)
            if info.get('disabled'):
                return {}
            clients=info['clients']
            if 'pair' in data:
                key=data['pair']
                if not re.fullmatch('[a-f0-9]{64}',key):
                    return {}
                code=C.sha256_text(key)[:8]
                if not allow_pair(code):
                    return {}
                with C.FileLock(self.file.parent/'connector.lock'):
                    if D.read(self.file)!=info:
                        return {}
                    clients.append(key)
                    D.save(self.file,info)
            elif not any(hmac.compare_digest(hmac.new(k.encode(),nonce.encode(),hashlib.sha256).hexdigest(),
                                             data.get('proof','')) for k in clients):
                return {}
            self.sessions={k:v for k,v in self.sessions.items() if v>now}
            token=secrets.token_urlsafe(32)
            self.sessions[token]=now+12*3600
            return dict(token=token)

    def active(self):
        info=D.read(self.file,{})
        return (not info.get('disabled') and info.get('port')==self.port and
                info.get('generation')==self.info.get('generation'))

    def valid(self,token):
        return self.sessions.get(token,0)>time.monotonic() and self.active()
