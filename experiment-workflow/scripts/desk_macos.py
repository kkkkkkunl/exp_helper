"""macOS integration. Keep native dependencies lazy for source and Windows users."""
import base64
import os
from pathlib import Path
import plistlib
import secrets
import socket
import subprocess
import sys

import _common as C
import desk_workspace as D

LABEL = 'org.labfolio.connector'


def script(source, *args):
    # Never interpolate paths, project data or prompts into AppleScript.
    result = subprocess.run(['/usr/bin/osascript', '-e', source, *args],
                            capture_output=True, text=True, timeout=180)
    if result.returncode:
        if '(-128)' in result.stderr:
            return ''
        raise C.SkillError('系统对话框不可用，请检查当前用户的权限')
    return result.stdout.removesuffix('\n')


def confirm(message):
    return script('''on run argv
    set dialogResult to display dialog (item 1 of argv) with title "Labfolio" buttons {"取消", "允许"} default button 1 cancel button 1
    return button returned of dialogResult
end run''', message) == '允许'


def notify(message):
    script('''on run argv
    display alert "Labfolio" message (item 1 of argv)
end run''', message)


def choose(kind, title):
    command = {'folder': 'choose folder', 'file': 'choose file',
               'app': 'choose application'}[kind]
    suffix = ' as alias' if kind == 'app' else ''
    return script('on run argv\nreturn POSIX path of (' + command +
                  ' with prompt (item 1 of argv)' + suffix + ')\nend run', title)


def open_item(target, *options):
    result = subprocess.run(['/usr/bin/open', *options, str(target)], capture_output=True, timeout=15)
    if result.returncode:
        raise C.SkillError('打开失败，请检查应用安装和文件权限')


def secret(account, value):
    try:
        import Security as S
        query = {S.kSecClass: S.kSecClassGenericPassword, S.kSecAttrService: 'Labfolio',
                 S.kSecAttrAccount: account}
        if value is None:
            status, data = S.SecItemCopyMatching({**query, S.kSecReturnData: True}, None)
            if status == S.errSecItemNotFound:
                return ''
            if not status:
                return bytes(data).decode('utf8')
        else:
            from Foundation import NSData
            raw = value.encode('utf8')
            fields = {S.kSecValueData: NSData.dataWithBytes_length_(raw, len(raw))}
            status = S.SecItemUpdate(query, fields)
            if status == S.errSecItemNotFound:
                status, _ = S.SecItemAdd({**query, **fields}, None)
            if not status:
                return
    except Exception:
        raise C.SkillError('无法访问 macOS 钥匙串，请检查授权和 PyObjC 组件') from None
    raise C.SkillError(f'钥匙串操作失败（{status}）')


def modulus(der):
    # SecKey exports PKCS#1. The browser expects a 2048-bit modulus and e=65537.
    if len(der) != 270 or der[:9] != bytes.fromhex('3082010a0282010100') or der[-5:] != b'\x02\x03\x01\x00\x01':
        raise ValueError('RSA 公钥格式不符')
    return der[9:-5]


def rsa(home, nonce=''):
    try:
        import Security as S
        from Foundation import NSData
        tag = ('org.labfolio.' + C.sha256_text(str(home))).encode('ascii')
        attrs = {S.kSecAttrKeyType: S.kSecAttrKeyTypeRSA,
                 S.kSecAttrApplicationTag: NSData.dataWithBytes_length_(tag, len(tag))}
        status, key = S.SecItemCopyMatching({**attrs, S.kSecClass: S.kSecClassKey,
            S.kSecAttrKeyClass: S.kSecAttrKeyClassPrivate, S.kSecReturnRef: True}, None)
        if status == S.errSecItemNotFound and not nonce:
            key, error = S.SecKeyCreateRandomKey({S.kSecAttrKeyType: S.kSecAttrKeyTypeRSA,
                S.kSecAttrKeySizeInBits: 2048, S.kSecPrivateKeyAttrs: {
                    S.kSecAttrApplicationTag: attrs[S.kSecAttrApplicationTag],
                    S.kSecAttrIsPermanent: True, S.kSecAttrIsExtractable: False}}, None)
            if error or key is None:
                raise ValueError
        elif status:
            raise ValueError
        if nonce:
            raw = nonce.encode('ascii')
            data, error = S.SecKeyCreateSignature(key, S.kSecKeyAlgorithmRSASignatureMessagePKCS1v15SHA256,
                NSData.dataWithBytes_length_(raw, len(raw)), None)
        else:
            data, error = S.SecKeyCopyExternalRepresentation(S.SecKeyCopyPublicKey(key), None)
        if error or data is None:
            raise ValueError
        return base64.b64encode(bytes(data) if nonce else modulus(bytes(data))).decode('ascii')
    except Exception:
        raise C.SkillError('无法使用钥匙串中的连接密钥，请检查授权和 PyObjC 组件') from None


def agent(args):
    return dict(Label=LABEL, ProgramArguments=args, RunAtLoad=True, ProcessType='Background')


def configure(desk, mode):
    path = Path.home()/'Library/LaunchAgents'/(LABEL+'.plist')
    file = desk.home/'connector.json'
    with C.FileLock(desk.home/'connector.lock'):
        info = D.read(file, {})
        if path.is_symlink() or (path.exists() and
                (not info.get('command') or path.read_bytes() != plistlib.dumps(agent(info['command'])))):
            raise C.SkillError('同名登录项不属于当前工作台，已保留原文件')
        if mode in ('disable', 'remove'):
            # The broker observes disabled and exits after returning the API receipt.
            disabled = dict(disabled=True, managed=bool(info.get('command') or info.get('managed')))
            D.save(file, disabled if mode == 'remove' else dict(info, disabled=True))
            path.unlink(missing_ok=True)
            return
        if mode != 'enable':
            raise C.SkillError('未知连接操作')
        args = [sys.executable, '-E', '-s', '-B', str(Path(__file__).with_name('workbench.py').resolve()), 'listen']
        if '/AppTranslocation/' in args[0]:
            raise C.SkillError('请先将应用移到“应用程序”目录并重新打开，再启用登录连接')
        public = rsa(desk.home)
        managed = bool(info.get('command') or info.get('managed'))
        if not info.get('port') or public != info.get('public'):
            with socket.socket() as probe:
                probe.bind(('127.0.0.1', 0))
                info = dict(port=probe.getsockname()[1], public=public, clients=[])
        domain = 'gui/' + str(os.getuid())
        if path.exists() and not info.get('disabled') and info.get('command') == args:
            with socket.socket() as probe:
                probe.settimeout(0.5)
                if probe.connect_ex(('127.0.0.1', info['port'])) == 0:
                    return
        # Only unload our own previously registered job.
        if managed or path.exists():
            subprocess.run(['/bin/launchctl', 'bootout', domain+'/'+LABEL], capture_output=True, timeout=15)
        info.update(command=args, disabled=False, generation=secrets.token_hex(16))
        C.atomic_write_text(path, plistlib.dumps(agent(args)).decode())
        try:
            D.save(file, info)
            subprocess.run(['/bin/launchctl', 'bootstrap', domain, str(path)],
                           capture_output=True, check=True, timeout=15)
        except (OSError, subprocess.SubprocessError):
            path.unlink(missing_ok=True)
            D.save(file, dict(info, disabled=True))
            raise C.SkillError('未能登记本机连接，请检查登录项权限后重试') from None


def prepare(desk):
    file = desk.home/'connector.json'
    if file.exists():
        return
    try:
        if confirm('允许登录时启动本机连接，以便双击 HTML 进入工作台？可在设置中移除。'):
            configure(desk, 'enable')
        else:
            D.save(file, dict(disabled=True))
    except (C.SkillError, OSError, subprocess.SubprocessError) as exc:
        try:
            notify('HTML 暂时仅提供只读摘要。' + str(exc))
        except (C.SkillError, OSError, subprocess.SubprocessError):
            pass
