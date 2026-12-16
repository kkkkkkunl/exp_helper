"""Build a private, self-contained Windows desktop distribution without pip."""
from pathlib import Path
import hashlib
import os
import subprocess
import sys
from zipfile import ZIP_DEFLATED,ZipFile
import tempfile


def build(output):
    source = Path(__file__).resolve().parent
    python = Path(sys.base_prefix)
    compiler = Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    output.mkdir(parents=True,exist_ok=True)
    bundle = output/'ExperimentDesk-portable.zip'
    def compile_cs(path,*args):
        subprocess.run([str(compiler),'/nologo','/target:winexe','/codepage:65001','/platform:x64',
                        '/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll',
                        '/out:'+str(path),*args,str(source/'desktop_setup.cs')],check=True)
    with tempfile.TemporaryDirectory(dir=output) as tmp, ZipFile(bundle,'w',ZIP_DEFLATED) as z:
        lines = []
        def add(file,name):
            lines.append(hashlib.sha256(file.read_bytes()).hexdigest()+'  '+name)
            z.write(file,name)
        for name,symbol in [('ExperimentDesk.exe','LAUNCH'),('Uninstall.exe','UNINSTALL')]:
            path = Path(tmp)/name
            compile_cs(path,'/define:'+symbol)
            add(path,name)
        import desk_pdf
        helper = Path(tmp)/'pages.exe'
        desk_pdf.compile_pages(helper)
        add(helper,'app/scripts/pages.exe')
        for name in ['python.exe','pythonw.exe','LICENSE.txt','python3.dll','python39.dll','vcruntime140.dll','vcruntime140_1.dll']:
            add(python/name,'runtime/'+name)
        excludes = {'test','tests','__pycache__','idlelib','ensurepip','site-packages','turtledemo','venv'}
        for directory in ['DLLs','Lib','tcl']:
            for path in (python/directory).rglob('*'):
                rel = path.relative_to(python)
                if (not path.is_file() or set(rel.parts)&excludes or path.suffix in ('.pyc','.pdb')
                        or path.name.startswith('_test')):
                    continue
                add(path,'runtime/'+rel.as_posix())
        for path in source.iterdir():
            if path.suffix in ('.py','.ps1') and path.name!='build_desktop.py':
                add(path,'app/scripts/'+path.name)
        import conversation_skill as rules
        rules.bundle([*rules.MODULES, *rules.DOMAINS])
        for ref in sorted(rules.ROOT.iterdir()):
            if ref.is_file() and ref.suffix in ('.md', '.json'):
                add(ref,'app/references/'+ref.name)
        add(source.parent/'SKILL.md','app/SKILL.md')
        for asset in (source.parent/'assets/workbench').iterdir():
            if asset.is_file():
                add(asset,'app/assets/workbench/'+asset.name)
        for name in ['experiment-record.template.md','experiment-project.template.yaml']:
            add(source.parent/'assets'/name,'app/assets/'+name)
        z.writestr('program.sha256','\n'.join(lines)+'\n')
        import desk_update
        import json
        z.writestr('release.json',json.dumps(dict(product='ExperimentDesk',version=desk_update.VERSION,state_version=4,planning_version=1)))
    compile_cs(output/'ExperimentDesk-setup.exe','/define:INSTALLER','/resource:'+str(bundle)+',bundle')
    for path in (bundle,output/'ExperimentDesk-setup.exe'):
        print(path,hashlib.sha256(path.read_bytes()).hexdigest())


if __name__=='__main__':
    build(Path(__file__).resolve().parents[2]/'dist'/'desktop')
