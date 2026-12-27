using System.Collections.Generic;
using UnityEngine;

namespace Traffic
{
    /// <summary>Cuts a simple polygon, convex or not, into triangles by removing its "ears" one by one.</summary>
    public static class Triangulator
    {
        public static float SignedArea(IReadOnlyList<Vector2> polygon)
        {
            float area = 0;
            for (int i = 0, j = polygon.Count - 1; i < polygon.Count; j = i++)
                area += Cross(polygon[j] - polygon[0], polygon[i] - polygon[0]);
            return area / 2;        // positive when counter-clockwise
        }

        /// <summary>Indices of the triangles, counter-clockwise. The polygon must be counter-clockwise.</summary>
        public static List<int> Triangulate(IReadOnlyList<Vector2> polygon)
        {
            var triangles = new List<int>();
            var remaining = new List<int>();
            for (int i = 0; i < polygon.Count; i++) remaining.Add(i);
            while (remaining.Count > 3)
            {
                int ear = FindEar(polygon, remaining);
                AddCorner(triangles, remaining, ear);
                remaining.RemoveAt(ear);
            }
            if (remaining.Count == 3) triangles.AddRange(remaining);
            return triangles;
        }

        static int FindEar(IReadOnlyList<Vector2> polygon, List<int> remaining)
        {
            for (int i = 0; i < remaining.Count; i++)
            {
                Corner(polygon, remaining, i, out Vector2 a, out Vector2 b, out Vector2 c);
                if (Cross(b - a, c - b) <= 0) continue;            // hollow corner
                bool empty = true;
                for (int j = 0; j < remaining.Count && empty; j++)
                {
                    Vector2 p = polygon[remaining[j]];
                    if (p != a && p != b && p != c) empty = !Contains(a, b, c, p);
                }
                if (empty) return i;
            }
            return 0;       // self-crossing polygon in the map data: carry on with an approximate shape
        }

        static void Corner(IReadOnlyList<Vector2> polygon, List<int> remaining, int i, out Vector2 a, out Vector2 b, out Vector2 c)
        {
            int n = remaining.Count;
            a = polygon[remaining[(i + n - 1) % n]];
            b = polygon[remaining[i]];
            c = polygon[remaining[(i + 1) % n]];
        }

        static void AddCorner(List<int> triangles, List<int> remaining, int i)
        {
            int n = remaining.Count;
            triangles.Add(remaining[(i + n - 1) % n]);
            triangles.Add(remaining[i]);
            triangles.Add(remaining[(i + 1) % n]);
        }

        static bool Contains(Vector2 a, Vector2 b, Vector2 c, Vector2 p)
        {
            return Cross(b - a, p - a) >= 0 && Cross(c - b, p - b) >= 0 && Cross(a - c, p - c) >= 0;
        }

        static float Cross(Vector2 a, Vector2 b) => a.x * b.y - a.y * b.x;
    }
}
