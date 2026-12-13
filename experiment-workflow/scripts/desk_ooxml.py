"""Small OOXML writers for editable text, tables and original images."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from xml.sax.saxutils import escape
import struct
import re

NS = 'http://schemas.openxmlformats.org/'
REL = NS+'officeDocument/2006/relationships'
DOC = NS+'wordprocessingml/2006/main'
PPT = NS+'presentationml/2006/main'
ART = NS+'drawingml/2006/main'
TYPES = 'application/vnd.openxmlformats-officedocument.'


def xml(value):
    return escape(re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', str(value)))


def dimensions(path):
    data=Path(path).read_bytes()
    if data.startswith(b'\x89PNG'):
        return struct.unpack('>II',data[16:24])
    if data.startswith(b'GIF'):
        return struct.unpack('<HH',data[6:10])
    if data.startswith(b'BM'):
        return struct.unpack('<II',data[18:26])
    if data[:2]==b'\xff\xd8':
        i=2
        while i+9<len(data) and data[i]==255:
            if data[i+1] in (192,193,194,195):
                height,width = struct.unpack('>HH',data[i+5:i+9])
                return width,height
            i+=2+int.from_bytes(data[i+2:i+4],'big')
    raise ValueError('无法判断图片尺寸 '+str(path))


def fit(path,width,height):
    w,h = dimensions(path)
    scale = min(width/w,height/h)
    return round(w*scale),round(h*scale)


class Package:
    def __init__(self,z):
        self.z=z
        self.types={}
        self.count=0

    def part(self,path,kind,body,links=()):
        self.z.writestr(path,body)
        self.types[path]=TYPES+kind+'+xml'
        if links:
            self.links(path,links)

    def links(self,path,links):
        f=Path(path)
        name=(f.parent/'_rels'/(f.name+'.rels')).as_posix()
        lines=[f'<Relationship Id="rId{i}" Type="{REL}/{kind}" Target="{to}"/>' for i,(kind,to) in enumerate(links,1)]
        self.z.writestr(name,'<Relationships xmlns="'+NS+'package/2006/relationships">'+''.join(lines)+'</Relationships>')

    def image(self,folder,path):
        self.count+=1
        key=f'media/{self.count}'+Path(path).suffix.lower()
        self.z.write(path,folder+'/'+key)
        return key

    def finish(self,main):
        self.links('',[('officeDocument',main)])
        defaults={'rels':'application/vnd.openxmlformats-package.relationships+xml','xml':'application/xml',
                  'png':'image/png','jpeg':'image/jpeg','jpg':'image/jpeg','bmp':'image/bmp','gif':'image/gif'}
        parts=''.join(f'<Default Extension="{k}" ContentType="{v}"/>' for k,v in defaults.items())
        parts+=''.join(f'<Override PartName="/{k}" ContentType="{v}"/>' for k,v in self.types.items())
        self.z.writestr('[Content_Types].xml',f'<Types xmlns="{NS}package/2006/content-types">{parts}</Types>')


def paragraph(text,size=10,bold=False):
    style = '<w:b/>' if bold else ''
    return ('<w:p><w:r><w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="Microsoft YaHei"/>'+style+
            f'<w:sz w:val="{size*2}"/></w:rPr><w:t xml:space="preserve">{xml(text)}</w:t></w:r></w:p>')


def word(job):
    with ZipFile(job['output'],'x',ZIP_DEFLATED) as z:
        pkg=Package(z)
        links=[('header','header1.xml'),('footer','footer1.xml')]
        pkg.part('word/header1.xml','wordprocessingml.header',f'<w:hdr xmlns:w="{DOC}">'+paragraph(job['header'])+'</w:hdr>')
        footer=paragraph(job['footer']+'   ')[:-6]+'<w:fldSimple w:instr="PAGE"/></w:p>'
        pkg.part('word/footer1.xml','wordprocessingml.footer',f'<w:ftr xmlns:w="{DOC}">'+footer+'</w:ftr>')
        doc=[f'<w:document xmlns:w="{DOC}" xmlns:r="{REL}" xmlns:a="{ART}" xmlns:wp="{NS}drawingml/2006/wordprocessingDrawing" xmlns:pic="{NS}drawingml/2006/picture"><w:body>']
        for block in job['blocks']:
            kind=block['kind']
            if kind=='break':
                doc.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
            elif kind=='table':
                n=block['cols']
                width=9500//n
                borders=''.join(f'<w:{x} w:val="single" w:sz="4" w:color="B0C9CB"/>' for x in ('top','bottom','left','right','insideH','insideV'))
                doc.append('<w:tbl><w:tblPr><w:tblBorders>'+borders+'</w:tblBorders></w:tblPr><w:tblGrid>'+f'<w:gridCol w:w="{width}"/>'*n+'</w:tblGrid>')
                for i,row in enumerate(block['rows']):
                    doc.append('<w:tr>'+('' if i else '<w:trPr><w:tblHeader/></w:trPr>'))
                    for cell in row+['']*(n-len(row)):
                        doc.append(f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/></w:tcPr>'+paragraph(cell,10,not i)+'</w:tc>')
                    doc.append('</w:tr>')
                doc.append('</w:tbl>')
            elif kind=='image':
                w,h=fit(block['path'],5900000,8200000)
                links.append(('image',pkg.image('word',block['path'])))
                rid=len(links)
                doc.append(f'<w:p><w:r><w:drawing><wp:inline><wp:extent cx="{w}" cy="{h}"/><wp:docPr id="{rid}" name="Image{rid}"/><a:graphic><a:graphicData uri="{NS}drawingml/2006/picture"><pic:pic><pic:nvPicPr><pic:cNvPr id="{rid}" name="Image"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="rId{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{w}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>')
            else:
                doc.append(paragraph(block['text'],block['size'],block['bold']))
        doc.append('<w:sectPr><w:headerReference w:type="default" r:id="rId1"/><w:footerReference w:type="default" r:id="rId2"/><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1300" w:bottom="1300" w:left="1100" w:right="1100" w:header="600" w:footer="600" w:gutter="0"/></w:sectPr></w:body></w:document>')
        pkg.part('word/document.xml','wordprocessingml.document.main',''.join(doc),links)
        pkg.finish('word/document.xml')


def shape(pos):
    x,y,w,h=[int(i*12700) for i in pos]
    return f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'


def textbox(i,text,pos,size,color='203946'):
    paragraphs=[]
    for line in str(text).splitlines():
        paragraphs.append(f'<a:p><a:r><a:rPr lang="zh-CN" sz="{size*100}"><a:solidFill><a:srgbClr val="{color}"/></a:solidFill><a:latin typeface="Calibri"/><a:ea typeface="Microsoft YaHei"/></a:rPr><a:t>{xml(line)}</a:t></a:r></a:p>')
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="Text {i}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr>'+
            shape(pos)+'<a:noFill/></p:spPr><p:txBody><a:bodyPr><a:normAutofit/></a:bodyPr><a:lstStyle/>'+
            (''.join(paragraphs) or '<a:p/>')+'</p:txBody></p:sp>')


def ppt(job):
    ns=f'xmlns:p="{PPT}" xmlns:a="{ART}" xmlns:r="{REL}"'
    start='<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
    end='</p:spTree></p:cSld>'
    with ZipFile(job['output'],'x',ZIP_DEFLATED) as z:
        pkg=Package(z)
        master='ppt/slideMasters/slideMaster1.xml'
        layout='ppt/slideLayouts/slideLayout1.xml'
        colors='bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" hlink="hlink" folHlink="folHlink" '+' '.join(f'accent{i}="accent{i}"' for i in range(1,7))
        pkg.part(master,'presentationml.slideMaster',f'<p:sldMaster {ns}>'+start+end+f'<p:clrMap {colors}/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>',[('slideLayout','../slideLayouts/slideLayout1.xml')])
        pkg.part(layout,'presentationml.slideLayout',f'<p:sldLayout {ns} type="blank" preserve="1">'+start+end+'</p:sldLayout>',[('slideMaster','../slideMasters/slideMaster1.xml')])
        links=[('slideMaster','slideMasters/slideMaster1.xml')]
        ids=[]
        for i,item in enumerate([job]+job['results'],1):
            refs=[('slideLayout','../slideLayouts/slideLayout1.xml')]
            content=textbox(2,item['title'],(42,26,880,60),30,'195D5A')
            if i==1:
                content+=textbox(3,item['identity'],(42,87,880,40),14)
                content+=textbox(4,item['purpose'],(42,143,880,123),19)
                content+=textbox(5,item['method'],(42,276,880,234),19)
            elif item.get('image'):
                w,h=fit(item['image'],850,370)
                refs.append(('image','../'+pkg.image('ppt',item['image'])))
                pos=shape(((960-w)/2,90+(370-h)/2,w,h))
                content+=f'<p:pic><p:nvPicPr><p:cNvPr id="3" name="Original"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="rId2"/><a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr>{pos}</p:spPr></p:pic>'
                content+=textbox(4,item['caption'],(42,473,880,45),13)
            else:
                content+=textbox(3,item['caption'],(42,102,880,390),19)
            pkg.part(f'ppt/slides/slide{i}.xml','presentationml.slide',f'<p:sld {ns}>'+start+content+end+'</p:sld>',refs)
            links.append(('slide',f'slides/slide{i}.xml'))
            ids.append(f'<p:sldId id="{255+i}" r:id="rId{i+1}"/>')
        pkg.part('ppt/presentation.xml','presentationml.presentation.main',f'<p:presentation {ns}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>'+''.join(ids)+'</p:sldIdLst><p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>',links)
        pkg.finish('ppt/presentation.xml')
