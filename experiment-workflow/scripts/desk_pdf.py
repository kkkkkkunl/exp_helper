"""Compose A4 preview and print pages with the platform's font renderer."""
from pathlib import Path
import os
import sys
import tempfile
import subprocess
import desk_workspace as D


def compile_pages(target):
    compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([compiler,'/nologo','/r:System.Drawing.dll','/r:System.Web.Extensions.dll',
                    '/out:'+str(target),Path(__file__).with_name('desktop_pages.cs')],check=True,
                   creationflags=subprocess.CREATE_NO_WINDOW)


def thumbnail(path):
    with tempfile.TemporaryDirectory() as tmp:
        if sys.platform=='darwin':
            dest=Path(tmp)/'preview.png'
            subprocess.run(['/usr/bin/sips','-s','format','png','-Z','2000',str(path),'--out',str(dest)],
                           capture_output=True,check=True,timeout=60)
            return dest.read_bytes()
        helper=Path(__file__).with_name('pages.exe')
        if not helper.exists():
            helper=Path(tmp)/'pages.exe'
            compile_pages(helper)
        dest=Path(tmp)/'preview.png'
        subprocess.run([helper,path,dest],check=True,timeout=60,creationflags=subprocess.CREATE_NO_WINDOW)
        return dest.read_bytes()


def render(job):
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        if sys.platform=='darwin':
            from desk_mac_pages import compose
            compose(job,folder)
        else:
            helper=Path(__file__).with_name('pages.exe')
            if not helper.exists():
                helper=folder/'pages.exe'
                compile_pages(helper)
            config=folder/'job.json'
            D.save(config,job)
            subprocess.run([helper,config],check=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        images=sorted(folder.glob('*.jpg'))
        with open(job['output'],'xb') as out:
            offsets=[]
            def obj(content):
                offsets.append(out.tell())
                out.write(f'{len(offsets)} 0 obj\n'.encode()+content+b'\nendobj\n')
            out.write(b'%PDF-1.4\n%\xff\xff\xff\xff\n')
            obj(b'<< /Type /Catalog /Pages 2 0 R >>')
            kids=' '.join(f'{3+3*i} 0 R' for i in range(len(images)))
            obj(f'<< /Type /Pages /Kids [{kids}] /Count {len(images)} >>'.encode())
            for i,img in enumerate(images):
                data=img.read_bytes()
                n=3+i*3
                obj(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.28 841.89] /Resources << /XObject << /Img {n+1} 0 R >> >> /Contents {n+2} 0 R >>'.encode())
                obj(f'<< /Type /XObject /Subtype /Image /Width 1240 /Height 1754 /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length {len(data)} >>\nstream\n'.encode()+data+b'\nendstream')
                draw=b'q 595.28 0 0 841.89 0 0 cm /Img Do Q'
                obj(f'<< /Length {len(draw)} >>\nstream\n'.encode()+draw+b'\nendstream')
            xref=out.tell()
            out.write(f'xref\n0 {len(offsets)+1}\n0000000000 65535 f \n'.encode())
            for offset in offsets:
                out.write(f'{offset:010} 00000 n \n'.encode())
            out.write(f'trailer\n<< /Size {len(offsets)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
