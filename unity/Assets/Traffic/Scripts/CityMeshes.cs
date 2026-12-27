using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace Traffic
{
    /// <summary>Builds the static city as a few large meshes: far cheaper to draw than thousands of objects.</summary>
    public static class CityMeshes
    {
        public const float LaneWidth = 3.2f;
        const float Overlap = 0.4f;                                 // hides the thin gaps between neighbouring roads
        const float JunctionHeight = 0.1f, RoadHeight = 0.2f, HighlightHeight = 0.3f;       // slightly apart, to avoid flickering

        public static Mesh Roads(CityMap map, GeoConverter geo)
        {
            var mesh = new MeshData();
            foreach (Road road in map.Roads) AddRoad(mesh, road, geo, RoadHeight);
            return mesh.ToMesh("Roads");
        }

        /// <summary>One road, just above the others, to highlight it.</summary>
        public static Mesh SingleRoad(Road road, GeoConverter geo)
        {
            var mesh = new MeshData();
            AddRoad(mesh, road, geo, HighlightHeight);
            return mesh.ToMesh("Highlighted road");
        }

        static void AddRoad(MeshData mesh, Road road, GeoConverter geo, float height)
        {
            List<Vector2> path = geo.ToGround(road.Path, closed: false);
            if (path.Count < 2) return;
            path[0] -= (path[1] - path[0]).normalized * Overlap;
            int last = path.Count - 1;
            path[last] += (path[last] - path[last - 1]).normalized * Overlap;
            mesh.AddRibbon(path, road.Lanes * LaneWidth + Overlap, height);
        }

        public static Mesh Junctions(CityMap map, GeoConverter geo)
        {
            var mesh = new MeshData();
            foreach (double[][] junction in map.Junctions)
                if (TryGetOutline(junction, geo, out List<Vector2> outline)) mesh.AddFlatPolygon(outline, JunctionHeight);
            return mesh.ToMesh("Junctions");
        }

        public static Mesh Buildings(CityMap map, GeoConverter geo)
        {
            var mesh = new MeshData();
            foreach (Building building in map.Buildings)
            {
                if (!TryGetOutline(building.Footprint, geo, out List<Vector2> outline)) continue;
                mesh.AddFlatPolygon(outline, building.Height);
                mesh.AddWalls(outline, building.Height);
            }
            return mesh.ToMesh("Buildings");
        }

        /// <summary>Counter-clockwise outline; false when the shape has no surface.</summary>
        static bool TryGetOutline(double[][] points, GeoConverter geo, out List<Vector2> outline)
        {
            outline = geo.ToGround(points, closed: true);
            if (outline.Count < 3) return false;
            float area = Triangulator.SignedArea(outline);
            if (area < 0) outline.Reverse();
            return Mathf.Abs(area) > 0.5f;
        }

        class MeshData
        {
            readonly List<Vector3> vertices = new List<Vector3>(), normals = new List<Vector3>();
            readonly List<int> triangles = new List<int>();

            int AddVertex(Vector2 ground, float height, Vector3 normal)
            {
                vertices.Add(new Vector3(ground.x, height, ground.y));
                normals.Add(normal);
                return vertices.Count - 1;
            }

            // Unity shows the side from which a triangle looks clockwise
            void AddTriangle(int a, int b, int c) { triangles.Add(a); triangles.Add(b); triangles.Add(c); }

            public void AddFlatPolygon(List<Vector2> outline, float height)
            {
                int first = vertices.Count;
                foreach (Vector2 p in outline) AddVertex(p, height, Vector3.up);
                List<int> corners = Triangulator.Triangulate(outline);
                for (int i = 0; i < corners.Count; i += 3)
                    AddTriangle(first + corners[i], first + corners[i + 2], first + corners[i + 1]);
            }

            public void AddWalls(List<Vector2> outline, float height)
            {
                for (int i = 0; i < outline.Count; i++)
                {
                    Vector2 p = outline[i], q = outline[(i + 1) % outline.Count], d = (q - p).normalized;
                    var outside = new Vector3(d.y, 0, -d.x);
                    int bottomP = AddVertex(p, 0, outside), topP = AddVertex(p, height, outside);
                    int bottomQ = AddVertex(q, 0, outside), topQ = AddVertex(q, height, outside);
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

            public Mesh ToMesh(string name)
            {
                var mesh = new Mesh { name = name, indexFormat = IndexFormat.UInt32 };
                mesh.SetVertices(vertices);
                mesh.SetNormals(normals);
                mesh.SetTriangles(triangles, 0);
                return mesh;
            }
        }
    }
}
