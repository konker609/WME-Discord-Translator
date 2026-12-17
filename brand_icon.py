"""Original icon shared by the Windows executable, window and tray."""
from PIL import Image, ImageDraw


def make_icon(size=256):
    # Draw at double resolution and downsample. Transparent corners and two
    # contrasting speech bubbles with opposite arrows stay readable at 16px.
    factor=3
    im=Image.new("RGBA",(256*factor,256*factor),(0,0,0,0))
    def box(coords): return tuple(round(v*factor) for v in coords)
    def poly(points): return [(round(x*factor),round(y*factor)) for x,y in points]
    mask=Image.new("L",im.size,0)
    ImageDraw.Draw(mask).rounded_rectangle(box((5,5,251,251)),radius=49*factor,fill=255)
    gradient=Image.new("RGBA",im.size)
    gd=ImageDraw.Draw(gradient)
    top=(28,51,80); bottom=(10,21,38)
    for y in range(im.height):
        t=y/max(1,im.height-1)
        rgb=tuple(round(a+(b-a)*t) for a,b in zip(top,bottom))
        gd.line((0,y,im.width-1,y),fill=(*rgb,255))
    im.paste(gradient,(0,0),mask)
    d=ImageDraw.Draw(im)
    d.rounded_rectangle(box((6,6,250,250)),radius=48*factor,outline=(75,115,148,255),width=2*factor)
    # Back bubble, blue. Dark contour cleanly separates the two shapes.
    d.polygon(poly([(179,111),(209,111),(218,151),(174,126)]),fill='#84c5ff',outline='#142944',width=4*factor)
    d.rounded_rectangle(box((93,42,225,129)),radius=28*factor,fill='#84c5ff',outline='#142944',width=4*factor)
    d.polygon(poly([(179,108),(209,108),(216,145),(180,125)]),fill='#84c5ff')
    # Rightward arrow, dark on ice blue.
    d.rounded_rectangle(box((119,78,194,91)),radius=6*factor,fill='#10253d')
    d.polygon(poly([(179,60),(203,84.5),(179,109)]),fill='#10253d')
    # Front bubble, teal; use a clear outline for overlap.
    d.polygon(poly([(31,172),(38,223),(79,194),(82,172)]),fill='#4cdbc9',outline='#142944',width=5*factor)
    d.rounded_rectangle(box((26,111,161,205)),radius=29*factor,fill='#4cdbc9',outline='#142944',width=5*factor)
    d.polygon(poly([(33,176),(39,215),(75,201),(73,178)]),fill='#4cdbc9')
    # Leftward arrow.
    d.rounded_rectangle(box((57,151,136,165)),radius=7*factor,fill='#102c2c')
    d.polygon(poly([(66,133),(40,158),(66,183)]),fill='#102c2c')
    return im.resize((size,size),Image.Resampling.LANCZOS)


def write_ico(path):
    make_icon(256).save(path,format='ICO',sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
