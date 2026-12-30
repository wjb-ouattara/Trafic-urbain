using System;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace Traffic.EditorTools
{
    /// <summary>Small images computed here rather than downloaded: windows, lamps and headlight beam.</summary>
    public static class TextureBuilder
    {
        const string Folder = SceneCreator.Root + "/Textures";

        /// <summary>16 rooms seen through a window: walls, a lit ceiling, furniture and curtains more or less open.</summary>
        public static Texture2D Rooms()
        {
            const int count = 4, size = 128;
            var random = new System.Random(3);
            var curtains = new (float left, float right, Color cloth, float furniture)[count * count];
            for (int i = 0; i < curtains.Length; i++)
            {
                float open = (float)random.NextDouble();
                Color cloth = Color.Lerp(new Color(0.78f, 0.74f, 0.66f), new Color(0.6f, 0.62f, 0.64f), (float)random.NextDouble());
                curtains[i] = (0.05f + 0.4f * open, 1 - (0.05f + 0.4f * (float)random.NextDouble()), cloth, 0.15f + 0.25f * (float)random.NextDouble());
            }
            return Save("Window Rooms", count * size, count * size, TextureWrapMode.Clamp, (x, y) =>
            {
                var (left, right, cloth, furniture) = curtains[y / size * count + x / size];
                float u = x % size / (float)size, v = y % size / (float)size;
                if (u < left || u > right) return cloth * (0.62f + 0.16f * Mathf.Sin(u * 75) + 0.14f * v);         // folds
                float light = 0.16f + 0.26f * v * v;
                if (v < furniture && u > left + 0.1f && u < right - 0.05f) light *= 0.45f;
                if (v > 0.86f && Mathf.Abs(u - 0.5f) < 0.07f) light = 0.9f;                                         // lamp
                return new Color(light, light * 0.95f, light * 0.86f);
            });
        }

        const int CurtainColumns = 32, CurtainRows = 64, PanePixels = 16;         // 1.5 x 1.8 m each, two rows per floor

        /// <summary>Glass facade of a tower, 48 m wide and 115 m high: blue panes of slightly different shades.</summary>
        public static Texture2D Curtain()
        {
            var random = new System.Random(5);
            var shades = new float[CurtainColumns * CurtainRows];
            for (int i = 0; i < shades.Length; i++) shades[i] = 0.75f + 0.5f * (float)random.NextDouble();
            return Save("Curtain Wall", CurtainColumns * PanePixels, CurtainRows * PanePixels, TextureWrapMode.Repeat, (x, y) =>
            {
                int row = y / PanePixels;
                if (x % PanePixels == 0 || y % PanePixels == 0) return new Color(0.2f, 0.22f, 0.24f);
                Color glass = row % 2 == 0 ? new Color(0.05f, 0.09f, 0.14f) : new Color(0.08f, 0.16f, 0.26f);     // floor slab, then window
                return glass * shades[row * CurtainColumns + x / PanePixels];
            });
        }

        /// <summary>Offices lit at night: groups of neighbouring windows, and a few whole floors.</summary>
        public static Texture2D CurtainLights()
        {
            var random = new System.Random(9);
            var lit = new Color[CurtainColumns * CurtainRows];
            for (int row = 1; row < CurtainRows; row += 2)
            {
                float busy = random.Next(6) == 0 ? 0.8f : 0.2f;
                Color light = Color.black;
                for (int column = 0; column < CurtainColumns; column++)
                {
                    if (column % 3 == 0)
                        light = random.NextDouble() > busy ? Color.black
                            : Color.Lerp(new Color(1, 0.74f, 0.42f), new Color(0.85f, 0.9f, 1), (float)random.NextDouble()) * (0.35f + 0.5f * (float)random.NextDouble());
                    lit[row * CurtainColumns + column] = light;
                }
            }
            return Save("Curtain Wall Lights", CurtainColumns * PanePixels, CurtainRows * PanePixels, TextureWrapMode.Repeat, (x, y) =>
                x % PanePixels == 0 || y % PanePixels == 0 ? Color.black : lit[y / PanePixels * CurtainColumns + x / PanePixels]);
        }

        /// <summary>4 shop windows under spotlights: two with goods on shelves, two with tables and hanging lamps.</summary>
        public static Texture2D Shops()
        {
            const int count = 4, width = 256, height = 160, columns = 14, shelves = 4;
            var random = new System.Random(11);
            var goods = new (Color colour, float size)[count * columns * shelves];
            for (int i = 0; i < goods.Length; i++)
                goods[i] = (Color.HSVToRGB(random.Next(4) == 0 ? 0.55f : 0.07f + 0.08f * (float)random.NextDouble(), 0.1f + 0.4f * (float)random.NextDouble(), 0.4f + 0.45f * (float)random.NextDouble()),
                            0.35f + 0.5f * (float)random.NextDouble());
            return Save("Shop Windows", count * width, height, TextureWrapMode.Clamp, (x, y) =>
            {
                float u = x % width / (float)width, v = y / (float)height;
                float spot = 0.55f + 0.45f * Mathf.Pow(Mathf.Abs(Mathf.Cos(u * Mathf.PI * 3)), 3) * v;
                if (v > 0.8f) return new Color(0.62f, 0.57f, 0.48f) * (v > 0.93f && Mathf.Abs(Mathf.Repeat(u * 6, 1) - 0.5f) < 0.12f ? 1.5f : 0.7f);
                if (x / width % 2 == 1)
                {
                    float table = Mathf.Abs(Mathf.Repeat(u * 3, 1) - 0.5f);
                    if (v > 0.6f && v < 0.68f && table < 0.09f) return new Color(1, 0.86f, 0.6f);                  // lamp shade
                    if (v >= 0.68f && table < 0.008f) return new Color(0.1f, 0.09f, 0.08f);
                    if (v > 0.26f && v < 0.3f && table < 0.3f) return new Color(0.55f, 0.36f, 0.2f) * spot;         // table top
                    if (v <= 0.26f && table < 0.03f || v < 0.42f && table > 0.36f && table < 0.42f) return new Color(0.16f, 0.12f, 0.09f);
                    float glow = 0.55f + 0.6f * Mathf.Exp(-14 * (table * table + (v - 0.55f) * (v - 0.55f)));
                    return (v < 0.12f ? new Color(0.34f, 0.29f, 0.25f) : new Color(0.62f, 0.52f, 0.4f)) * glow;
                }
                float row = v / 0.8f * shelves, column = u * columns;
                var (colour, size) = goods[(x / width * columns + (int)column) * shelves + Mathf.Min(shelves - 1, (int)row)];
                float inRow = Mathf.Repeat(row, 1), inColumn = Mathf.Repeat(column, 1);
                if (inRow < 0.07f) return new Color(0.5f, 0.46f, 0.4f) * spot;
                bool good = inRow < 0.07f + size && inColumn > 0.1f && inColumn < 0.9f;
                return (good ? colour : new Color(0.3f, 0.27f, 0.23f)) * spot;
            });
        }

        /// <summary>Colours of the awnings. No red: on this street, red means accident.</summary>
        public static Texture2D Cloths() =>
            Save("Awning Cloths", 4, 1, TextureWrapMode.Clamp, (x, y) => new[]
            {
                new Color(0.12f, 0.35f, 0.27f), new Color(0.13f, 0.22f, 0.4f), new Color(0.82f, 0.62f, 0.24f), new Color(0.88f, 0.84f, 0.74f),
            }[x], FilterMode.Point);

        public static Texture2D Lamps() =>
            Save("Vehicle Lamps", 8, 4, TextureWrapMode.Clamp, (x, y) => x < 4 ? new Color(1, 0.96f, 0.85f) : new Color(1, 0.06f, 0.04f), filter: FilterMode.Point);

        public static Texture2D Beam() =>
            Save("Headlight Beam", 64, 128, TextureWrapMode.Clamp, (x, y) =>
            {
                float far = y / 127f, side = Mathf.Abs(x / 63f - 0.5f) * 2, width = 0.35f + 0.6f * far;
                float strength = Mathf.SmoothStep(1, 0, side / width) * Mathf.SmoothStep(0, 1, far * 6) * (1 - far) * (1 - far);
                return new Color(strength, strength, strength, 1);
            });

        static Texture2D Save(string name, int width, int height, TextureWrapMode wrap, Func<int, int, Color> colourAt, FilterMode filter = FilterMode.Trilinear)
        {
            var image = new Texture2D(width, height, TextureFormat.RGB24, false);
            for (int y = 0; y < height; y++)
                for (int x = 0; x < width; x++) image.SetPixel(x, y, colourAt(x, y));
            Directory.CreateDirectory(Folder);
            string path = $"{Folder}/{name}.png";
            File.WriteAllBytes(path, image.EncodeToPNG());
            UnityEngine.Object.DestroyImmediate(image);
            AssetDatabase.ImportAsset(path);
            var importer = (TextureImporter)AssetImporter.GetAtPath(path);
            importer.wrapMode = wrap;
            importer.filterMode = filter;
            importer.anisoLevel = 8;
            importer.textureCompression = TextureImporterCompression.Uncompressed;
            importer.SaveAndReimport();
            return AssetDatabase.LoadAssetAtPath<Texture2D>(path);
        }
    }
}
