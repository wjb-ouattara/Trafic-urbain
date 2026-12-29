using System;
using System.Collections.Generic;
using System.IO;
using Newtonsoft.Json.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

namespace Traffic.EditorTools
{
    /// <summary>
    /// Turns downloaded car models (glTF, in the CarSources folder next to Assets) into one mesh per car, with parts in the order
    /// of RealCar. The downloads are heavy and stay out of Git: without them, the cars already prepared in the project are used.
    /// </summary>
    public static class CarBuilder
    {
        const string Sources = "CarSources/", Output = SceneCreator.Root + "/Models/Cars/";

        const float GlassMargin = 0.022f;       // metres

        class Source
        {
            public string Name;
            public Color32 Paint;                               // body colour in the original texture, replaced by ours
            public string FrontLamps, RearLamps;                // meshes that shine at night
            public RectInt[] Logos = { }, Badges = { }, Plates = { };   // places in the texture, from its top left corner
        }

        static readonly Source[] Known =
        {
            new Source
            {
                Name = "Logan", Paint = new Color32(0, 60, 110, 255), FrontLamps = "Object_3", RearLamps = "Object_4",
                Logos = new[] { new RectInt(552, 555, 46, 50), new RectInt(520, 640, 46, 64) },
                Badges = new[] { new RectInt(1856, 1850, 50, 60) },
                Plates = new[] { new RectInt(1497, 278, 24, 126), new RectInt(1962, 764, 24, 134) },
            },
        };

        public static RealCar[] Build((string name, Color colour)[] paints)
        {
            var cars = new List<RealCar>();
            foreach (Source source in Known)
            {
                string folder = Output + source.Name + "/";
                if (File.Exists(Sources + source.Name + "/scene.gltf"))
                {
                    Directory.CreateDirectory(folder);
                    Prepare(source, folder);
                }
                if (File.Exists(folder + "Shape.asset")) cars.Add(Load(folder, paints));
            }
            return cars.ToArray();
        }

        static void Prepare(Source source, string folder)
        {
            string from = Sources + source.Name + "/", textures = from + "textures/";
            Color32[] original = Read(textures + "exterior_baseColor.png", out int size);
            foreach (RectInt logo in source.Logos) Fill(original, size, logo, source.Paint);
            SaveMesh(BuildShape(source, from, original, size), folder + "Shape.asset");

            // paint becomes white in the texture, so that the material can give it any colour
            Color32[] body = Array.ConvertAll(original, c => Repaint(c, source.Paint, new Color32(255, 255, 255, 255)));
            Color32[] metal = Read(textures + "exterior_metallicRoughness.png", out _);     // green: roughness, blue: metal
            for (int i = 0; i < metal.Length; i++)
            {
                float paint = PaintShare(original[i], source.Paint);
                metal[i] = new Color32((byte)Mathf.Lerp(metal[i].b, 30, paint), 0, 0, (byte)Mathf.Lerp(255 - metal[i].g, 225, paint));
            }
            Color32[] normal = Read(textures + "exterior_normal.png", out _);
            foreach (RectInt logo in source.Logos) Fill(normal, size, logo, new Color32(128, 128, 255, 255));
            foreach (RectInt badge in source.Badges) Fill(body, size, badge, new Color32(42, 42, 42, 255));
            foreach (RectInt plate in source.Plates) Fill(body, size, plate, new Color32(225, 225, 220, 255));
            Color32[] interior = Array.ConvertAll(Read(textures + "interior_baseColor.png", out int interiorSize), c => Repaint(c, source.Paint, new Color32(50, 50, 50, 255)));

            Write(folder + "Body.png", body, size, 2, TextureKind.Colour);
            Write(folder + "Metal.png", metal, size, 2, TextureKind.Data);
            Write(folder + "Normal.png", normal, size, 2, TextureKind.Normal);
            Write(folder + "Interior.png", interior, interiorSize, 4, TextureKind.Colour);
            Write(folder + "Glass.png", Read(textures + "exterior_transparent_baseColor.png", out int glassSize), glassSize, 2, TextureKind.Colour);
            File.Copy(from + "license.txt", folder + "License.txt", true);
        }

        static RealCar Load(string folder, (string name, Color colour)[] paints)
        {
            Texture2D body = Texture("Body"), metal = Texture("Metal"), normal = Texture("Normal");
            Texture2D Texture(string name) => AssetDatabase.LoadAssetAtPath<Texture2D>(folder + name + ".png");
            Material Exterior(string name, Color colour)
            {
                Material material = Lit(folder + name + ".mat", body, colour);
                material.SetTexture("_MetallicGlossMap", metal);
                material.SetTexture("_BumpMap", normal);
                material.SetFloat("_Smoothness", 1);        // multiplies the texture
                material.EnableKeyword("_METALLICSPECGLOSSMAP");
                material.EnableKeyword("_NORMALMAP");
                return material;
            }
            Material interior = Lit(folder + "Interior.mat", Texture("Interior"), Color.white);
            interior.SetFloat("_Smoothness", 0.2f);
            Material glass = Lit(folder + "Glass.mat", Texture("Glass"), Color.white);
            glass.SetFloat("_Smoothness", 0.96f);
            glass.SetFloat("_Surface", 1);                  // transparent, but its reflections stay strong
            glass.SetFloat("_BlendModePreserveSpecular", 1);
            glass.SetFloat("_SrcBlend", (float)BlendMode.One);
            glass.SetFloat("_DstBlend", (float)BlendMode.OneMinusSrcAlpha);
            glass.SetFloat("_SrcBlendAlpha", (float)BlendMode.One);
            glass.SetFloat("_DstBlendAlpha", (float)BlendMode.OneMinusSrcAlpha);
            glass.SetFloat("_ZWrite", 0);
            glass.SetOverrideTag("RenderType", "Transparent");
            glass.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            glass.EnableKeyword("_ALPHAPREMULTIPLY_ON");
            glass.renderQueue = (int)RenderQueue.Transparent;
            return new RealCar
            {
                Shape = AssetDatabase.LoadAssetAtPath<Mesh>(folder + "Shape.asset"),
                Paints = Array.ConvertAll(paints, p => Exterior(p.name, p.colour)),
                Crashed = Exterior("Crashed", new Color(0.85f, 0.02f, 0.03f)),
                Body = Exterior("Body", Color.white),
                Interior = interior,
                Glass = glass,
            };
        }

        static Material Lit(string path, Texture2D texture, Color colour)
        {
            var material = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (material == null) AssetDatabase.CreateAsset(material = new Material(Shader.Find("Universal Render Pipeline/Lit")), path);
            material.SetTexture("_BaseMap", texture);
            material.SetColor("_BaseColor", colour);
            material.enableInstancing = true;
            EditorUtility.SetDirty(material);
            return material;
        }

        // ---- shape ----

        // places inside a triangle where the texture is read
        static readonly Vector3[] Samples =
        {
            new Vector3(0.34f, 0.33f, 0.33f), new Vector3(0.8f, 0.1f, 0.1f), new Vector3(0.1f, 0.8f, 0.1f), new Vector3(0.1f, 0.1f, 0.8f),
            new Vector3(0.45f, 0.45f, 0.1f), new Vector3(0.45f, 0.1f, 0.45f), new Vector3(0.1f, 0.45f, 0.45f),
        };

        /// <summary>The model is in centimetres: x forward, y up, z to the right. It ends in a cube of size 1 facing north, nose on its front face.</summary>
        static Mesh BuildShape(Source source, string from, Color32[] texture, int textureSize)
        {
            JObject gltf = JObject.Parse(File.ReadAllText(from + "scene.gltf"));
            byte[] data = File.ReadAllBytes(from + "scene.bin");
            Vector3 size = VehicleView.SizeOf("car");
            var vertices = new List<Vector3>();
            var normals = new List<Vector3>();
            var tangents = new List<Vector4>();
            var uvs = new List<Vector2>();
            var parts = new List<int>[RealCar.PartCount];
            for (int i = 0; i < parts.Length; i++) parts[i] = new List<int>();

            float nose = float.MinValue;
            foreach (JToken mesh in gltf["meshes"])
                nose = Mathf.Max(nose, (float)gltf["accessors"][(int)mesh["primitives"][0]["attributes"]["POSITION"]]["max"][0]);

            foreach (JToken mesh in gltf["meshes"])
                foreach (JToken primitive in mesh["primitives"])
                {
                    JToken attributes = primitive["attributes"];
                    float[] position = Floats(gltf, data, (int)attributes["POSITION"], 3), normal = Floats(gltf, data, (int)attributes["NORMAL"], 3),
                            tangent = Floats(gltf, data, (int)attributes["TANGENT"], 4), uv = Floats(gltf, data, (int)attributes["TEXCOORD_0"], 2);
                    int[] corners = Indices(gltf, data, (int)primitive["indices"]);
                    string material = (string)gltf["materials"][(int)primitive["material"]]["name"], name = (string)mesh["name"];

                    void Add(int part, int from, int count, Vector2? lamp)
                    {
                        var known = new Dictionary<int, int>();
                        for (int c = from; c < from + count; c++)
                        {
                            int v = corners[from + count - 1 - (c - from)];         // the change of axes is a mirror: faces are turned over
                            if (!known.TryGetValue(v, out int index))
                            {
                                index = vertices.Count;
                                known.Add(v, index);
                                var place = new Vector3(position[3 * v + 2] / 100, position[3 * v + 1] / 100 - size.y / 2, (position[3 * v] - nose) / 100 + size.z / 2);
                                // seen from far away, a simplified interior would come through the windows
                                if (part == RealCar.GlassPart) place += new Vector3(normal[3 * v + 2], normal[3 * v + 1], normal[3 * v]) * GlassMargin;
                                vertices.Add(new Vector3(place.x / size.x, place.y / size.y, place.z / size.z));
                                normals.Add(new Vector3(normal[3 * v + 2] * size.x, normal[3 * v + 1] * size.y, normal[3 * v] * size.z).normalized);
                                Vector3 along = new Vector3(tangent[4 * v + 2] / size.x, tangent[4 * v + 1] / size.y, tangent[4 * v] / size.z).normalized;
                                tangents.Add(new Vector4(along.x, along.y, along.z, -tangent[4 * v + 3]));
                                uvs.Add(lamp ?? new Vector2(uv[2 * v], 1 - uv[2 * v + 1]));
                            }
                            parts[part].Add(index);
                        }
                    }

                    if (material == "interior") Add(RealCar.InteriorPart, 0, corners.Length, null);
                    else if (material == "exterior_transparent") Add(RealCar.GlassPart, 0, corners.Length, null);
                    else
                    {
                        // sorted first, so that neighbours keep sharing their corners
                        var painted = new List<int>();
                        var other = new List<int>();
                        for (int t = 0; t < corners.Length; t += 3)
                        {
                            // a triangle with some paint is painted: otherwise that place would stay white
                            float paint = 0;
                            foreach (Vector3 w in Samples)
                            {
                                float u = 0, v = 0;
                                for (int k = 0; k < 3; k++) { u += w[k] * uv[2 * corners[t + k]]; v += w[k] * uv[2 * corners[t + k] + 1]; }
                                paint += PaintShare(texture[Mathf.Clamp((int)(v * textureSize), 0, textureSize - 1) * textureSize + Mathf.Clamp((int)(u * textureSize), 0, textureSize - 1)], source.Paint);
                            }
                            (paint > 0.1f * Samples.Length ? painted : other).AddRange(new[] { corners[t], corners[t + 1], corners[t + 2] });
                        }
                        int count = painted.Count;
                        painted.AddRange(other);
                        corners = painted.ToArray();
                        Add(RealCar.PaintPart, 0, count, null);
                        Add(RealCar.BodyPart, count, corners.Length - count, null);
                    }
                    if (name == source.FrontLamps) Add(RealCar.LampsPart, 0, corners.Length, VehicleModelBuilder.White);
                    if (name == source.RearLamps) Add(RealCar.LampsPart, 0, corners.Length, VehicleModelBuilder.RedLamp);
                }

            Mesh beam = VehicleModelBuilder.Beam(size).ToMesh("Beam");
            foreach (int corner in beam.triangles) parts[RealCar.BeamPart].Add(vertices.Count + corner);
            vertices.AddRange(beam.vertices);
            normals.AddRange(beam.normals);
            uvs.AddRange(beam.uv);
            foreach (Vector3 _ in beam.vertices) tangents.Add(new Vector4(1, 0, 0, 1));
            UnityEngine.Object.DestroyImmediate(beam);

            var shape = new Mesh { name = source.Name, indexFormat = vertices.Count > 65535 ? IndexFormat.UInt32 : IndexFormat.UInt16 };
            shape.SetVertices(vertices);
            shape.SetNormals(normals);
            shape.SetTangents(tangents);
            shape.SetUVs(0, uvs);
            shape.subMeshCount = parts.Length;
            for (int i = 0; i < parts.Length; i++) shape.SetTriangles(parts[i], i);
            int full = shape.triangles.Length / 3;
            MeshLodUtility.GenerateMeshLods(shape);         // lighter versions, chosen by Unity according to the distance
            Debug.Log($"Car {source.Name}: {full} triangles, {vertices.Count} vertices, {shape.lodCount} levels of detail");
            return shape;
        }

        static int Start(JObject gltf, int accessor, out int stride, out int count, int packed)
        {
            JToken a = gltf["accessors"][accessor], view = gltf["bufferViews"][(int)a["bufferView"]];
            stride = (int?)view["byteStride"] ?? packed;
            count = (int)a["count"];
            return ((int?)view["byteOffset"] ?? 0) + ((int?)a["byteOffset"] ?? 0);
        }

        static float[] Floats(JObject gltf, byte[] data, int accessor, int width)
        {
            int start = Start(gltf, accessor, out int stride, out int count, width * 4);
            var values = new float[count * width];
            for (int i = 0; i < count; i++)
                for (int k = 0; k < width; k++) values[i * width + k] = BitConverter.ToSingle(data, start + i * stride + k * 4);
            return values;
        }

        static int[] Indices(JObject gltf, byte[] data, int accessor)
        {
            bool small = (int)gltf["accessors"][accessor]["componentType"] == 5123;
            int start = Start(gltf, accessor, out int stride, out int count, small ? 2 : 4);
            var values = new int[count];
            for (int i = 0; i < count; i++) values[i] = small ? BitConverter.ToUInt16(data, start + i * stride) : BitConverter.ToInt32(data, start + i * stride);
            return values;
        }

        static void SaveMesh(Mesh mesh, string path)
        {
            var existing = AssetDatabase.LoadAssetAtPath<Mesh>(path);
            if (existing == null) { AssetDatabase.CreateAsset(mesh, path); return; }
            EditorUtility.CopySerialized(mesh, existing);       // keeps the references of the scene
            UnityEngine.Object.DestroyImmediate(mesh);
        }

        // ---- textures: pixels are kept from the top left corner, like in the glTF files ----

        enum TextureKind { Colour, Data, Normal }

        static float PaintShare(Color32 c, Color32 paint) => Mathf.Clamp01((c.b - c.r) / (float)(paint.b - paint.r));

        static Color32 Repaint(Color32 c, Color32 paint, Color32 wanted)
        {
            float share = PaintShare(c, paint);
            byte Mix(byte value, byte old, byte target) => (byte)Mathf.Clamp(value + share * (target - old), 0, 255);
            return new Color32(Mix(c.r, paint.r, wanted.r), Mix(c.g, paint.g, wanted.g), Mix(c.b, paint.b, wanted.b), c.a);
        }

        static void Fill(Color32[] pixels, int size, RectInt place, Color32 colour)
        {
            for (int y = place.yMin; y < place.yMax; y++)
                for (int x = place.xMin; x < place.xMax; x++) pixels[y * size + x] = colour;
        }

        static Color32[] Read(string path, out int size)
        {
            var texture = new Texture2D(2, 2);
            texture.LoadImage(File.ReadAllBytes(path));
            size = texture.width;
            Color32[] pixels = Flip(texture.GetPixels32(), size);
            UnityEngine.Object.DestroyImmediate(texture);
            return pixels;
        }

        static Color32[] Flip(Color32[] pixels, int size)
        {
            var flipped = new Color32[pixels.Length];
            for (int y = 0; y < size; y++) Array.Copy(pixels, y * size, flipped, (size - 1 - y) * size, size);
            return flipped;
        }

        /// <summary>Written divide times smaller: each pixel is the average of a square.</summary>
        static void Write(string path, Color32[] pixels, int size, int divide, TextureKind kind)
        {
            int small = size / divide, count = divide * divide;
            var result = new Color32[small * small];
            for (int y = 0; y < small; y++)
                for (int x = 0; x < small; x++)
                {
                    int r = 0, g = 0, b = 0, a = 0;
                    for (int dy = 0; dy < divide; dy++)
                        for (int dx = 0; dx < divide; dx++)
                        {
                            Color32 c = pixels[(y * divide + dy) * size + x * divide + dx];
                            r += c.r; g += c.g; b += c.b; a += c.a;
                        }
                    result[y * small + x] = new Color32((byte)(r / count), (byte)(g / count), (byte)(b / count), (byte)(a / count));
                }
            var texture = new Texture2D(small, small, TextureFormat.RGBA32, false);
            texture.SetPixels32(Flip(result, small));
            File.WriteAllBytes(path, texture.EncodeToPNG());
            UnityEngine.Object.DestroyImmediate(texture);
            AssetDatabase.ImportAsset(path);
            var importer = (TextureImporter)AssetImporter.GetAtPath(path);
            importer.textureType = kind == TextureKind.Normal ? TextureImporterType.NormalMap : TextureImporterType.Default;
            importer.sRGBTexture = kind == TextureKind.Colour;
            importer.textureCompression = TextureImporterCompression.CompressedHQ;
            importer.anisoLevel = 4;
            importer.SaveAndReimport();
        }
    }
}
