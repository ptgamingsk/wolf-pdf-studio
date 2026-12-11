from pathlib import Path
from PIL import Image, ImageDraw

out = Path(__file__).resolve().parent
image = Image.new('RGBA', (512, 512))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((8, 8, 504, 504), 120, fill='#171c1a')
draw.polygon([(89,105),(185,155),(256,133),(327,155),(423,105),(400,269),
              (354,347),(256,416),(158,347),(112,269)], fill='#53fc18')
draw.polygon([(124,153),(174,184),(142,226)], fill='#171c1a')
draw.polygon([(388,153),(338,184),(370,226)], fill='#171c1a')
draw.polygon([(145,244),(224,279),(203,304),(162,287)], fill='#171c1a')
draw.polygon([(367,244),(288,279),(309,304),(350,287)], fill='#171c1a')
draw.polygon([(220,337),(292,337),(256,373)], fill='#171c1a')
image.save(out.parent / 'assets/wolf.png')
image.save(out.parent / 'assets/wolf.ico', sizes=[(16,16),(32,32),(48,48),(128,128),(256,256)])
for side in (44, 50, 150):
    image.resize((side, side), Image.Resampling.LANCZOS).save(out / f'Logo{side}.png')
