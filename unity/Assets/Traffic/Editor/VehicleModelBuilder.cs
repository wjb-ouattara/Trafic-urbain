using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace Traffic.EditorTools
{
    /// <summary>
    /// Turns the Kenney models (Models/Kenney, CC0) into one mesh per vehicle that fits in a cube of size 1.
    /// Parts of each mesh: paint, details, lamps, headlight beam. The motorcycle is made here from simple shapes.
    /// </summary>
    public static class VehicleModelBuilder
    {
        const string Source = SceneCreator.Root + "/Models/Kenney/", Output = SceneCreator.Root + "/Models/";
        // places in the lamp texture: left half white, right half red
        public static readonly Vector2 White = new Vector2(0.25f, 0.5f), RedLamp = new Vector2(0.75f, 0.5f);

        public static VehicleModels Build()
        {
            var cars = new List<Mesh>();
            foreach (string car in new[] { "sedan", "hatchback-sports", "suv", "sedan-sports", "suv-luxury" })
                cars.Add(FromKenney(car, "car"));
            return new VehicleModels
            {
                Cars = cars.ToArray(),
                Van = FromKenney("van", "van"),
                Truck = FromKenney("delivery", "truck"),
                Motorcycle = BuildMotorcycle(),
            };
        }

        class Part
        {
            public Vector3[] Vertices, Normals;
            public Vector2[] Uvs;
            public int[] Triangles;
            public bool IsWheel;
        }

        static Mesh FromKenney(string file, string type)
        {
            string path = Source + file + ".fbx";
            var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(path) ?? throw new FileNotFoundException(path);
            var parts = new List<Part>();
            var bounds = new Bounds();
            foreach (MeshFilter filter in prefab.GetComponentsInChildren<MeshFilter>())
            {
                Mesh mesh = filter.sharedMesh;
                Matrix4x4 place = prefab.transform.worldToLocalMatrix * filter.transform.localToWorldMatrix;
                Matrix4x4 turn = place.inverse.transpose;
                var part = new Part
                {
                    Vertices = Array.ConvertAll(mesh.vertices, v => place.MultiplyPoint3x4(v)),
                    Normals = Array.ConvertAll(mesh.normals, n => turn.MultiplyVector(n).normalized),
                    Uvs = mesh.uv, Triangles = mesh.triangles, IsWheel = filter.name.StartsWith("wheel"),
                };
                foreach (Vector3 v in part.Vertices)
                    if (parts.Count == 0 && v == part.Vertices[0]) bounds = new Bounds(v, Vector3.zero); else bounds.Encapsulate(v);
                parts.Add(part);
            }

            // real size: the body is stretched, the wheels stay round
            Vector3 size = VehicleView.SizeOf(type);
            var stretch = new Vector3(size.x / bounds.size.x, size.y / bounds.size.y, size.z / bounds.size.z);
            Vector3 origin = bounds.center;
            foreach (Part part in parts)
            {
                var own = new Bounds(part.Vertices[0], Vector3.zero);
                foreach (Vector3 v in part.Vertices) own.Encapsulate(v);
                Vector3 centre = Vector3.Scale(own.center - origin, stretch);
                float wheel = Mathf.Min(stretch.z, stretch.y * 1.12f);
                if (part.IsWheel) centre.y = -size.y / 2 + own.extents.y * wheel;
                for (int i = 0; i < part.Vertices.Length; i++)
                {
                    part.Vertices[i] = part.IsWheel
                        ? centre + Vector3.Scale(part.Vertices[i] - own.center, new Vector3(stretch.x, wheel, wheel))
                        : Vector3.Scale(part.Vertices[i] - origin, stretch);
                    if (!part.IsWheel)
                        part.Normals[i] = new Vector3(part.Normals[i].x / stretch.x, part.Normals[i].y / stretch.y, part.Normals[i].z / stretch.z).normalized;
                }
            }

            MeshData paint = new MeshData(), details = new MeshData();
            foreach (Part part in parts)
                for (int t = 0; t < part.Triangles.Length; t += 3)
                {
                    int[] corners = { part.Triangles[t], part.Triangles[t + 1], part.Triangles[t + 2] };
                    MeshData target = !part.IsWheel && IsPaint(part, t) ? paint : details;
                    target.AddRawTriangle(Array.ConvertAll(corners, i => Divide(part.Vertices[i], size)),
                                          Array.ConvertAll(corners, i => Vector3.Scale(part.Normals[i], size).normalized),
                                          Array.ConvertAll(corners, i => part.Uvs[i]));
                }
            float height = type == "car" ? 0.68f : 0.85f, side = size.x * 0.34f;
            float front = SurfaceAt(parts, side, height - size.y / 2, 1), back = SurfaceAt(parts, side, height + 0.08f - size.y / 2, -1);
            return Save(file, paint, details, Lamps(size, height, side, front, back), Beam(size));
        }

        /// <summary>The Kenney palette has four rows. The bright colours of the bodies are all in the second one.</summary>
        static bool IsPaint(Part part, int triangle)
        {
            float v = (part.Uvs[part.Triangles[triangle]].y + part.Uvs[part.Triangles[triangle + 1]].y + part.Uvs[part.Triangles[triangle + 2]].y) / 3;
            return v > 0.5f && v < 0.75f;
        }

        /// <summary>Where the body begins at this place, seen from the front (towards = 1) or from the back (-1).</summary>
        static float SurfaceAt(List<Part> parts, float x, float y, int towards)
        {
            float best = 0;
            foreach (Part part in parts)
                for (int t = 0; t < part.Triangles.Length && !part.IsWheel; t += 3)
                {
                    Vector3 a = part.Vertices[part.Triangles[t]], b = part.Vertices[part.Triangles[t + 1]], c = part.Vertices[part.Triangles[t + 2]];
                    // weights of the corners at (x, y): all positive when the point is inside the triangle
                    float area = (b.x - a.x) * (c.y - a.y) - (c.x - a.x) * (b.y - a.y);
                    if (Mathf.Abs(area) < 1e-6f) continue;
                    float v = ((x - a.x) * (c.y - a.y) - (c.x - a.x) * (y - a.y)) / area, w = ((b.x - a.x) * (y - a.y) - (x - a.x) * (b.y - a.y)) / area;
                    if (v < 0 || w < 0 || v + w > 1) continue;
                    float z = a.z + v * (b.z - a.z) + w * (c.z - a.z);
                    if (z * towards > best * towards) best = z;
                }
            return best;
        }

        static int Distance(Color32 a, Color32 b) => Mathf.Abs(a.r - b.r) + Mathf.Abs(a.g - b.g) + Mathf.Abs(a.b - b.b);

        static Vector3 Divide(Vector3 v, Vector3 size) => new Vector3(v.x / size.x, v.y / size.y, v.z / size.z);

        /// <summary>White lamps at the front, red ones at the back. height is above the ground, in metres.</summary>
        static MeshData Lamps(Vector3 size, float height, float side, float front, float back)
        {
            var lamps = new MeshData();
            foreach (float x in side > 0 ? new[] { -side, side } : new[] { 0f })
            {
                var lamp = Divide(new Vector3(0.32f, 0.16f, 0.08f), size);
                lamps.AddBox(Divide(new Vector3(x, height - size.y / 2, front), size), lamp, Quaternion.identity, White);
                lamps.AddBox(Divide(new Vector3(x, height + 0.08f - size.y / 2, back), size), lamp, Quaternion.identity, RedLamp);
            }
            return lamps;
        }

        /// <summary>Light on the ground in front of the vehicle: a flat image, much cheaper than real lights.</summary>
        public static MeshData Beam(Vector3 size)
        {
            var beam = new MeshData();
            float y = 0.05f - size.y / 2, near = size.z / 2 + 0.2f, far = near + 13;
            Vector3 P(float x, float z) => Divide(new Vector3(x, y, z), size);
            beam.AddImage(P(-3, near), P(-3, far), P(3, far), P(3, near));
            return beam;
        }

        static Mesh BuildMotorcycle()
        {
            Vector3 size = VehicleView.SizeOf("motorcycle");
            MeshData paint = new MeshData(), details = new MeshData();
            Vector2 dark = Details.Dark, rider = Details.Blue, light = Details.Light;
            Vector3 P(float x, float y, float z) => Divide(new Vector3(x, y - size.y / 2, z), size);
            Vector3 S(float x, float y, float z) => Divide(new Vector3(x, y, z), size);
            foreach (float z in new[] { -0.72f, 0.72f }) AddWheel(details, size, z, dark);
            paint.AddBox(P(0, 0.72f, 0.15f), S(0.26f, 0.28f, 0.75f), Quaternion.identity);
            paint.AddBox(P(0, 0.66f, 0.72f), S(0.14f, 0.1f, 0.4f), Quaternion.identity);
            details.AddBox(P(0, 0.45f, 0), S(0.24f, 0.32f, 0.6f), Quaternion.identity, dark);
            details.AddBox(P(0, 0.82f, -0.5f), S(0.26f, 0.1f, 0.65f), Quaternion.identity, dark);
            details.AddBox(P(0, 0.98f, 0.5f), S(0.7f, 0.05f, 0.05f), Quaternion.identity, dark);
            details.AddBox(P(0, 0.7f, 0.62f), S(0.08f, 0.6f, 0.08f), Quaternion.identity, dark);
            // rider
            foreach (float x in new[] { -0.19f, 0.19f })
            {
                details.AddBox(P(x, 0.78f, -0.08f), S(0.15f, 0.16f, 0.5f), Quaternion.identity, dark);
                details.AddBox(P(x, 0.55f, 0.12f), S(0.13f, 0.45f, 0.14f), Quaternion.identity, dark);
                details.AddBox(P(x * 1.45f, 1.05f, 0.2f), S(0.1f, 0.1f, 0.55f), Quaternion.identity, rider);
            }
            details.AddBox(P(0, 1.05f, -0.2f), S(0.4f, 0.5f, 0.24f), Quaternion.identity, rider);
            details.AddBox(P(0, 1.36f, -0.14f), S(0.24f, 0.24f, 0.27f), Quaternion.identity, light);
            return Save("motorcycle", paint, details, Lamps(size, 0.82f, 0, 0.72f, -0.83f), Beam(size));
        }

        static void AddWheel(MeshData mesh, Vector3 size, float z, Vector2 uv)
        {
            const int sides = 14;
            const float radius = 0.33f, half = 0.06f;
            Vector3 P(float x, int i)
            {
                float angle = 2 * Mathf.PI * i / sides;
                return Divide(new Vector3(x, radius + radius * Mathf.Sin(angle) - size.y / 2, z + radius * Mathf.Cos(angle)), size);
            }
            var left = new Vector3[sides];
            var right = new Vector3[sides];
            for (int i = 0; i < sides; i++)
            {
                left[i] = P(-half, i);
                right[sides - 1 - i] = P(half, i);
                mesh.AddFace(uv, P(-half, i), P(half, i), P(half, i + 1), P(-half, i + 1));
            }
            mesh.AddFace(uv, left);
            mesh.AddFace(uv, right);
        }

        /// <summary>Points of the Kenney palette that have the wanted tones.</summary>
        static class Details
        {
            public static readonly Vector2 Dark = Find(new Color32(45, 45, 55, 255)), Blue = Find(new Color32(60, 90, 150, 255)),
                                           Light = Find(new Color32(235, 235, 235, 255));

            static Vector2 Find(Color32 wanted)
            {
                var palette = new Texture2D(2, 2);
                palette.LoadImage(File.ReadAllBytes(Source + "Textures/colormap.png"));
                Color32[] pixels = palette.GetPixels32();
                int best = 0, width = palette.width;
                for (int i = 0; i < pixels.Length; i++)
                    if (Distance(pixels[i], wanted) < Distance(pixels[best], wanted)) best = i;
                var place = new Vector2((best % width + 0.5f) / width, (best / width + 0.5f) / palette.height);
                UnityEngine.Object.DestroyImmediate(palette);
                return place;
            }
        }

        static Mesh Save(string name, params MeshData[] parts)
        {
            Mesh mesh = MeshData.Combine(name, parts);
            string path = Output + name + ".asset";
            var existing = AssetDatabase.LoadAssetAtPath<Mesh>(path);
            if (existing == null)
            {
                AssetDatabase.CreateAsset(mesh, path);
                return mesh;
            }
            EditorUtility.CopySerialized(mesh, existing);       // keeps the references of the scene
            existing.name = name;
            UnityEngine.Object.DestroyImmediate(mesh);
            return existing;
        }
    }
}
