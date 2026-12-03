using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;

namespace NextraAxisVM
{
    /// <summary>
    /// Nexiy, the Nextra mascot, as AxisVM's toolbar icon: the same geometry as NextraRhinoGh's NexiyArt (art units, the
    /// figure spans about x 0..72, y 1..74), drawn large with anti-aliasing, then reduced to the icon size. AxisVM wants a
    /// BMP with one transparent colour (magenta), so pixels are either the figure (alpha >= 50 %) or magenta.
    /// </summary>
    static class NexiyIcon
    {
        static readonly Color Lime = Color.FromArgb(0xa6, 0xe5, 0x53);
        static readonly Color Ink = Color.FromArgb(0x1c, 0x2a, 0x22);
        static readonly Color White = Color.White;

        /// <summary>The figure with real transparency (32-bit ARGB, size x size), for the layered window that follows AxisVM.</summary>
        public static Bitmap Figure(int size)
        {
            var bmp = new Bitmap(size, size, PixelFormat.Format32bppArgb);
            using (var g = Graphics.FromImage(bmp))
            {
                g.Clear(Color.Transparent);
                g.SmoothingMode = SmoothingMode.AntiAlias;
                float s = size / 78f;
                g.ScaleTransform(s, s);
                g.TranslateTransform(3, 1);
                Draw(g);
            }
            return bmp;
        }

        public static byte[] Bmp(int size)
        {
            const int big = 128;
            using (var hi = new Bitmap(big, big, PixelFormat.Format32bppArgb))
            {
                using (var g = Graphics.FromImage(hi))
                {
                    g.Clear(Color.Transparent);
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    float s = big / 78f;                      // art box x -3..75, y -1..77 into the bitmap
                    g.ScaleTransform(s, s);
                    g.TranslateTransform(3, 1);
                    Draw(g);
                }
                using (var lo = new Bitmap(size, size, PixelFormat.Format32bppArgb))
                {
                    using (var g = Graphics.FromImage(lo))
                    {
                        g.Clear(Color.Transparent);
                        g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                        g.PixelOffsetMode = PixelOffsetMode.HighQuality;
                        g.DrawImage(hi, new Rectangle(0, 0, size, size));
                    }
                    using (var bmp = new Bitmap(size, size, PixelFormat.Format24bppRgb))
                    {
                        for (int y = 0; y < size; y++)
                            for (int x = 0; x < size; x++)
                            {
                                Color c = lo.GetPixel(x, y);
                                // straight colour of a premultiplied-looking edge: the figure's own colour, never a pink fringe
                                bmp.SetPixel(x, y, c.A >= 128 ? Color.FromArgb(c.R, c.G, c.B) : Color.Magenta);
                            }
                        using (var ms = new MemoryStream())
                        {
                            bmp.Save(ms, ImageFormat.Bmp);
                            return ms.ToArray();
                        }
                    }
                }
            }
        }

        /// The figure in its normal pose: white helmet, lime body, arms and legs, dark eyes, a white smile.
        static void Draw(Graphics g)
        {
            // helmet: dark outline under a white fill (as paint-order: stroke in the SVG)
            Box(g, White, 2.4f, 7.6f, 19, 57, 6);
            Box(g, White, 2.4f, 30, 1, 12, 16.4f);
            Box(g, White, 2.4f, 19.2f, 7, 6.4f, 12); Box(g, White, 2.4f, 46.4f, 7, 6.4f, 12);
            Box(g, White, 2.4f, 13.6f, 11, 5.6f, 8); Box(g, White, 2.4f, 52.8f, 11, 5.6f, 8);
            using (var b = new SolidBrush(White))
            {
                g.FillRectangle(b, 7.6f, 19, 57, 6); g.FillRectangle(b, 30, 1, 12, 18);
                g.FillRectangle(b, 19.2f, 7, 6.4f, 13); g.FillRectangle(b, 46.4f, 7, 6.4f, 13);
                g.FillRectangle(b, 13.6f, 11, 5.6f, 9); g.FillRectangle(b, 52.8f, 11, 5.6f, 9);
            }
            // arms, legs, torso
            Box(g, Lime, 2f, 0.4f, 41, 9.6f, 9.6f);
            Box(g, Lime, 2f, 62, 41, 9.6f, 9.6f);
            Box(g, Lime, 2f, 18, 64, 9.2f, 10);
            Box(g, Lime, 2f, 45, 64, 9.2f, 10);
            Box(g, Lime, 2f, 9.6f, 29.5f, 53, 35.4f);
            // eyes and smile, slightly bolder than the large figure so they survive 16 px
            using (var b = new SolidBrush(Ink))
            {
                g.FillRectangle(b, 20, 35, 6.6f, 11);
                g.FillRectangle(b, 45.4f, 35, 6.6f, 11);
            }
            using (var p = new Pen(White, 4f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                g.DrawBezier(p, 17, 50, 29, 56, 43, 56, 55, 50);
        }

        static void Box(Graphics g, Color fill, float w, float x, float y, float width, float height)
        {
            float h = w / 2;
            using (var ink = new SolidBrush(Ink)) g.FillRectangle(ink, x - h, y - h, width + w, height + w);
            using (var b = new SolidBrush(fill)) g.FillRectangle(b, x, y, width, height);
        }
    }
}
