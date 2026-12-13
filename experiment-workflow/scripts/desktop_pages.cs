using System;
using System.IO;
using System.Drawing;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using System.Text;

class Pages {
    const int Width=1240, Height=1754, Margin=92, Bottom=1620;
    static int y, page;
    static Bitmap bitmap;
    static Graphics canvas;
    static string folder;
    static dynamic job;
    static Font FontFor(int size,bool strong=false) {
        return new Font("Microsoft YaHei",size*2, strong ? FontStyle.Bold : FontStyle.Regular,GraphicsUnit.Pixel);
    }
    static void Next() {
        if (bitmap!=null) {
            using(var font=FontFor(10)) {
                canvas.DrawString((string)job["footer"],font,Brushes.DimGray,Margin,1665);
                canvas.DrawString(page.ToString(),font,Brushes.DimGray,Width-145,1665);
            }
            canvas.Dispose();
            bitmap.Save(Path.Combine(folder,page.ToString("D5")+".jpg"),ImageFormat.Jpeg);
            bitmap.Dispose();
        }
        page++;
        bitmap=new Bitmap(Width,Height);
        canvas=Graphics.FromImage(bitmap);
        canvas.Clear(Color.White);
        canvas.TextRenderingHint=TextRenderingHint.AntiAliasGridFit;
        using(var font=FontFor(10)) canvas.DrawString((string)job["header"],font,Brushes.DimGray,Margin,47);
        canvas.DrawLine(Pens.Gray,Margin,85,Width-Margin,85);
        y=112;
    }
    static void Row(dynamic values,int count,bool header) {
        int width=(Width-2*Margin)/count;
        if (width<58) throw new Exception("Table too wide");
        using(var font=FontFor(10,header)) {
            int height=40;
            foreach(string s in values) height=Math.Max(height,18+(int)Math.Ceiling(canvas.MeasureString(s,font,width-16).Height));
            if(height>Bottom-115) throw new Exception("Oversized cell");
            if (y+height>Bottom) Next();
            for(int i=0;i<count;i++) {
                int x=Margin+i*width;
                if(header) canvas.FillRectangle(Brushes.AliceBlue,x,y,width,height);
                canvas.DrawRectangle(Pens.LightGray,x,y,width,height);
                if(i<values.Length) canvas.DrawString((string)values[i],font,Brushes.Black,new RectangleF(x+8,y+8,width-16,height-10));
            }
            y+=height;
        }
    }
    static void Main(string[] args) {
        if(args.Length==2) {
            using(var src=Image.FromFile(args[0])) {
                double ratio=Math.Min(1.0,2000.0/Math.Max(src.Width,src.Height));
                using(var preview=new Bitmap(src,Math.Max(1,(int)(src.Width*ratio)),Math.Max(1,(int)(src.Height*ratio))))
                    preview.Save(args[1],ImageFormat.Png);
            }
            return;
        }
        folder=Path.GetDirectoryName(args[0]);
        job=new JavaScriptSerializer(){MaxJsonLength=30000000}.DeserializeObject(File.ReadAllText(args[0]));
        Next();
        foreach(dynamic block in job["blocks"]) {
            string kind=block["kind"];
            if(kind=="break") Next();
            else if(kind=="image") {
                using(var img=Image.FromFile((string)block["path"])) {
                    double scale=Math.Min(1050.0/img.Width,1460.0/img.Height);
                    int w=(int)(scale*img.Width),h=(int)(scale*img.Height);
                    if(y+h>Bottom) Next();
                    canvas.DrawImage(img,(Width-w)/2,y,w,h);
                    y+=h+15;
                }
            } else if(kind=="table") {
                bool first=true;
                foreach(dynamic cells in block["rows"]) {
                    Row(cells,(int)block["cols"],first);
                    first=false;
                }
                y+=15;
            } else {
                using(var font=FontFor((int)block["size"],(int)block["bold"]!=0)) {
                    string s=(string)block["text"];
                    if(y>Bottom-70) Next();
                    while(s.Length>0) {
                        int fitted,lines;
                        var area=new SizeF(Width-2*Margin,Bottom-y);
                        var measure=canvas.MeasureString(s,font,area,StringFormat.GenericDefault,out fitted,out lines);
                        if(fitted==0) { Next(); continue; }
                        canvas.DrawString(s.Substring(0,fitted),font,Brushes.Black,new RectangleF(new PointF(Margin,y),area));
                        y+=(int)Math.Ceiling(measure.Height)+8;
                        s=s.Substring(fitted);
                        if(s.Length>0) Next();
                    }
                }
            }
        }
        Next();
        canvas.Dispose();
        bitmap.Dispose();
    }
}
