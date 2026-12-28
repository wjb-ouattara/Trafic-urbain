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
        const int Windows = 8, Cell = 64;           // 8 x 8 windows of 64 pixels, see Showcase.TilesPerImage

        public static Texture2D Facade()
        {
            var wall = new Color(0.9f, 0.87f, 0.8f);
            return Save("Facade", Windows * Cell, Windows * Cell, TextureWrapMode.Repeat, (x, y) =>
            {
                int u = x % Cell, v = y % Cell;
                if (v < 3) return wall * 0.82f;                                             // floor line
                if (u < 15 || u > 48 || v < 16 || v > 52) return v >= 12 && v < 16 && u >= 12 && u <= 51 ? wall * 0.75f : wall;
                if (u < 18 || u > 45 || v < 19 || v > 49 || Mathf.Abs(u - 32) < 2) return new Color(0.96f, 0.96f, 0.95f);
                return Color.Lerp(new Color(0.16f, 0.22f, 0.3f), new Color(0.36f, 0.46f, 0.56f), (v - 19) / 30f);
            });
        }

        /// <summary>About one window out of three is lit at night. The seed keeps the image identical each time.</summary>
        public static Texture2D FacadeLights()
        {
            var random = new System.Random(7);
            var lit = new Color[Windows * Windows];
            for (int i = 0; i < lit.Length; i++)
                lit[i] = random.NextDouble() > 0.35 ? Color.black
                    : Color.Lerp(new Color(1, 0.72f, 0.38f), new Color(0.95f, 0.92f, 0.8f), (float)random.NextDouble()) * (0.55f + 0.45f * (float)random.NextDouble());
            return Save("Facade Lights", Windows * Cell, Windows * Cell, TextureWrapMode.Repeat, (x, y) =>
            {
                int u = x % Cell, v = y % Cell;
                bool glass = u >= 18 && u <= 45 && v >= 19 && v <= 49 && Mathf.Abs(u - 32) >= 2;
                return glass ? lit[y / Cell * Windows + x / Cell] : Color.black;
            });
        }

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
