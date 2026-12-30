using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace Traffic
{
    /// <summary>Collects simple shapes and turns them into one mesh. Ground points are (east, north).</summary>
    public class MeshData
    {
        readonly List<Vector3> vertices = new List<Vector3>(), normals = new List<Vector3>();
        readonly List<Vector2> uvs = new List<Vector2>();
        readonly List<int> triangles = new List<int>();

        int AddVertex(Vector3 position, Vector3 normal, Vector2 uv = default)
        {
            vertices.Add(position);
            normals.Add(normal);
            uvs.Add(uv);
            return vertices.Count - 1;
        }

        int AddVertex(Vector2 ground, float height, Vector3 normal, Vector2 uv = default) =>
            AddVertex(new Vector3(ground.x, height, ground.y), normal, uv);

        // Unity shows the side from which a triangle looks clockwise
        void AddTriangle(int a, int b, int c) { triangles.Add(a); triangles.Add(b); triangles.Add(c); }

        /// <summary>metric: texture coordinates in metres.</summary>
        public void AddFlatPolygon(List<Vector2> outline, float height, bool metric = false)
        {
            int first = vertices.Count;
            foreach (Vector2 p in outline) AddVertex(p, height, Vector3.up, metric ? p : default);
            List<int> corners = Triangulator.Triangulate(outline);
            for (int i = 0; i < corners.Count; i += 3)
                AddTriangle(first + corners[i], first + corners[i + 2], first + corners[i + 1]);
        }

        /// <summary>
        /// Vertical walls. When tile is given (in metres), a texture of tilesPerImage x tilesPerImage windows is laid
        /// so that every wall shows whole windows only.
        /// </summary>
        public void AddWalls(List<Vector2> outline, float height, float tile = 0, int tilesPerImage = 1, int shift = 0)
        {
            for (int i = 0; i < outline.Count; i++)
            {
                Vector2 p = outline[i], q = outline[(i + 1) % outline.Count], d = (q - p).normalized;
                var outside = new Vector3(d.y, 0, -d.x);
                float left = 0, right = 0, top = 0;
                if (tile > 0)
                {
                    left = (float)((shift + i * 3) % tilesPerImage) / tilesPerImage;
                    right = left + Mathf.Floor((q - p).magnitude / tile + 0.3f) / tilesPerImage;
                    top = Mathf.Max(1, Mathf.Round(height / tile)) / tilesPerImage;
                }
                int bottomP = AddVertex(p, 0, outside, new Vector2(left, 0)), topP = AddVertex(p, height, outside, new Vector2(left, top));
                int bottomQ = AddVertex(q, 0, outside, new Vector2(right, 0)), topQ = AddVertex(q, height, outside, new Vector2(right, top));
                AddTriangle(bottomP, topP, topQ);
                AddTriangle(bottomP, topQ, bottomQ);
            }
        }

        public void AddRibbon(List<Vector2> path, float width, float height)
        {
            int previousLeft = 0, previousRight = 0;
            for (int i = 0; i < path.Count; i++)
            {
                Vector2 before = i > 0 ? (path[i] - path[i - 1]).normalized : (path[1] - path[0]).normalized;
                Vector2 after = i < path.Count - 1 ? (path[i + 1] - path[i]).normalized : before;
                Vector2 direction = (before + after).normalized;
                if (direction == Vector2.zero) direction = after;       // U-turn in the path
                var side = new Vector2(-direction.y, direction.x);
                // keep the width constant in bends, within reason
                float stretch = 1 / Mathf.Max(0.5f, Vector2.Dot(direction, after));
                int left = AddVertex(path[i] + side * (width / 2 * stretch), height, Vector3.up);
                int right = AddVertex(path[i] - side * (width / 2 * stretch), height, Vector3.up);
                if (i > 0)
                {
                    AddTriangle(previousLeft, left, right);
                    AddTriangle(previousLeft, right, previousRight);
                }
                previousLeft = left;
                previousRight = right;
            }
        }

        /// <summary>Flat-sided shape around an axis: 4 sides and equal radii make a post, many sides a wheel.</summary>
        public void AddCylinder(Vector3 from, Vector3 to, float radiusFrom, float radiusTo, int sides, Vector2 uv = default)
        {
            Quaternion turn = Quaternion.FromToRotation(Vector3.up, to - from);
            Vector3 Edge(int i) => turn * Quaternion.Euler(0, 360f * i / sides, 0) * Vector3.forward;
            for (int i = 0; i < sides; i++)
            {
                Vector3 a = Edge(i), b = Edge(i + 1);
                AddFace(uv, from + a * radiusFrom, from + b * radiusFrom, to + b * radiusTo, to + a * radiusTo);
                if (radiusTo > 0) AddFace(uv, to, to + a * radiusTo, to + b * radiusTo);
                if (radiusFrom > 0) AddFace(uv, from, from + b * radiusFrom, from + a * radiusFrom);
            }
        }

        public void AddBox(Vector3 centre, Vector3 size, Quaternion rotation, Vector2 uv = default)
        {
            foreach (Vector3 n in new[] { Vector3.up, Vector3.down, Vector3.left, Vector3.right, Vector3.forward, Vector3.back })
            {
                Vector3 u = Mathf.Abs(n.y) > 0.5f ? Vector3.forward : Vector3.up, v = Vector3.Cross(n, u);
                Vector3 P(float a, float b) => centre + rotation * Vector3.Scale((n + u * a + v * b) / 2, size);
                AddFace(uv, P(-1, -1), P(1, -1), P(1, 1), P(-1, 1));
            }
        }

        /// <summary>Convex face, corners in clockwise order for the viewer.</summary>
        public void AddFace(Vector2 uv, params Vector3[] corners)
        {
            Vector3 normal = Vector3.Cross(corners[1] - corners[0], corners[2] - corners[0]).normalized;
            int first = vertices.Count;
            foreach (Vector3 corner in corners) AddVertex(corner, normal, uv);
            for (int i = 2; i < corners.Length; i++) AddTriangle(first, first + i - 1, first + i);
        }

        /// <summary>Convex face, clockwise for the viewer, with texture coordinates in metres: the pattern goes on from wall to wall.</summary>
        public void AddSurface(params Vector3[] corners)
        {
            Vector3 normal = Vector3.Cross(corners[1] - corners[0], corners[2] - corners[0]).normalized;
            Vector3 u = Mathf.Abs(normal.y) > 0.7f ? Vector3.right : Vector3.Cross(normal, Vector3.up).normalized, v = Vector3.Cross(u, normal);
            int first = vertices.Count;
            foreach (Vector3 corner in corners) AddVertex(corner, normal, new Vector2(Vector3.Dot(corner, u), Vector3.Dot(corner, v)));
            for (int i = 2; i < corners.Length; i++) AddTriangle(first, first + i - 1, first + i);
        }

        /// <summary>Like AddBox, with texture coordinates in metres.</summary>
        public void AddMetricBox(Vector3 centre, Vector3 size, Quaternion rotation)
        {
            foreach (Vector3 n in new[] { Vector3.up, Vector3.down, Vector3.left, Vector3.right, Vector3.forward, Vector3.back })
            {
                Vector3 u = Mathf.Abs(n.y) > 0.5f ? Vector3.forward : Vector3.up, v = Vector3.Cross(n, u);
                Vector3 P(float a, float b) => centre + rotation * Vector3.Scale((n + u * a + v * b) / 2, size);
                AddSurface(P(-1, -1), P(1, -1), P(1, 1), P(-1, 1));
            }
        }

        /// <summary>Rectangle whose corners carry the corners of a texture: bottom left, top left, top right, bottom right.</summary>
        public void AddImage(Vector3 a, Vector3 b, Vector3 c, Vector3 d) => AddImage(a, b, c, d, new Rect(0, 0, 1, 1));

        /// <summary>The same with a part of a texture only.</summary>
        public void AddImage(Vector3 a, Vector3 b, Vector3 c, Vector3 d, Rect image)
        {
            Vector3 normal = Vector3.Cross(b - a, c - a).normalized;
            int first = AddVertex(a, normal, image.min);
            AddVertex(b, normal, new Vector2(image.xMin, image.yMax));
            AddVertex(c, normal, image.max);
            AddVertex(d, normal, new Vector2(image.xMax, image.yMin));
            AddTriangle(first, first + 1, first + 2);
            AddTriangle(first, first + 2, first + 3);
        }

        public void AddRawTriangle(Vector3[] corners, Vector3[] cornerNormals, Vector2[] cornerUvs)
        {
            int first = vertices.Count;
            for (int i = 0; i < 3; i++) AddVertex(corners[i], cornerNormals[i], cornerUvs[i]);
            AddTriangle(first, first + 1, first + 2);
        }

        public Mesh ToMesh(string name) => Combine(name, this);

        /// <summary>One mesh with one part per item, so that each part can have its own material.</summary>
        public static Mesh Combine(string name, params MeshData[] parts)
        {
            var vertices = new List<Vector3>();
            var normals = new List<Vector3>();
            var uvs = new List<Vector2>();
            var starts = new List<int>();
            foreach (MeshData part in parts)
            {
                starts.Add(vertices.Count);
                vertices.AddRange(part.vertices);
                normals.AddRange(part.normals);
                uvs.AddRange(part.uvs);
            }
            var mesh = new Mesh { name = name, indexFormat = vertices.Count > 65535 ? IndexFormat.UInt32 : IndexFormat.UInt16 };
            mesh.SetVertices(vertices);
            mesh.SetNormals(normals);
            mesh.SetUVs(0, uvs);
            mesh.subMeshCount = parts.Length;
            for (int i = 0; i < parts.Length; i++) mesh.SetTriangles(parts[i].triangles, i, true, starts[i]);
            return mesh;
        }
    }
}
