using System.Collections.Generic;
using UnityEngine;

namespace Traffic
{
    /// <summary>Shapes placed along one wall of a building at a time: x along the wall, y up, z towards the outside, in metres.</summary>
    public abstract class WallBuilder
    {
        Vector3 origin, along;
        protected Vector3 Outwards { get; private set; }

        /// <summary>Chooses the wall between these two points of a counter-clockwise outline, and gives its length.</summary>
        protected float StartWall(Vector2 from, Vector2 to)
        {
            Vector2 d = (to - from).normalized;
            origin = Ground(from);
            along = Ground(d);
            Outwards = new Vector3(d.y, 0, -d.x);
            return (to - from).magnitude;
        }

        protected Vector3 At(float x, float y, float z) => origin + along * x + Vector3.up * y + Outwards * z;

        protected void Panel(MeshData mesh, float x0, float x1, float y0, float y1, float z)
        {
            if (x1 - x0 > 0.001f && y1 - y0 > 0.001f) mesh.AddSurface(At(x0, y0, z), At(x0, y1, z), At(x1, y1, z), At(x1, y0, z));
        }

        protected void Picture(MeshData mesh, float x0, float x1, float y0, float y1, float z, Rect image) =>
            mesh.AddImage(At(x0, y0, z), At(x0, y1, z), At(x1, y1, z), At(x1, y0, z), image);

        protected void Box(MeshData mesh, float x0, float x1, float y0, float y1, float z0, float z1)
        {
            Panel(mesh, x0, x1, y0, y1, z1);
            mesh.AddSurface(At(x0, y1, z1), At(x0, y1, z0), At(x1, y1, z0), At(x1, y1, z1));
            mesh.AddSurface(At(x0, y0, z0), At(x0, y0, z1), At(x1, y0, z1), At(x1, y0, z0));
            mesh.AddSurface(At(x0, y0, z0), At(x0, y1, z0), At(x0, y1, z1), At(x0, y0, z1));
            mesh.AddSurface(At(x1, y0, z1), At(x1, y1, z1), At(x1, y1, z0), At(x1, y0, z0));
        }

        /// <summary>The same outline, larger (or smaller when negative) by this distance.</summary>
        public static List<Vector2> Offset(List<Vector2> outline, float distance)
        {
            var result = new List<Vector2>();
            for (int i = 0; i < outline.Count; i++)
            {
                Vector2 p = outline[i];
                Vector2 a = (p - outline[(i + outline.Count - 1) % outline.Count]).normalized, b = (outline[(i + 1) % outline.Count] - p).normalized;
                Vector2 na = new Vector2(a.y, -a.x), nb = new Vector2(b.y, -b.x), sum = na + nb;
                result.Add(p + sum * (distance / Mathf.Max(0.3f, 1 + Vector2.Dot(na, nb))));     // sharp corners are kept short
            }
            return result;
        }

        protected static Vector3 Ground(Vector2 p) => new Vector3(p.x, 0, p.y);
    }
}
