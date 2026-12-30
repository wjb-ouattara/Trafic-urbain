using System;
using System.Collections.Generic;
using UnityEngine;

namespace Traffic
{
    /// <summary>
    /// The landmark of the district: two glass towers on a base of shops. Footprints and heights are those of the map;
    /// the facades follow the general look of the place, not its plans.
    /// </summary>
    public class TwinCenter : WallBuilder
    {
        // middle of the two towers
        const double Lon = -7.632330, Lat = 33.586592;
        const float Radius = 50, TowerHeight = 100;             // metres
        const float CurtainWidth = 48, CurtainHeight = 115.2f;  // covered by the image of the glass facade
        const float Crown = 8, ShopHeight = 4.6f, ShopWidth = 5;

        readonly MeshData cladding = new MeshData(), metal = new MeshData(), roof = new MeshData();
        readonly MeshData curtain = new MeshData(), shops = new MeshData(), sign = new MeshData(), glow = new MeshData();
        int faces;

        /// <summary>In the order of TrafficMaterials.TwinCenterParts and TwinCenterPanes.</summary>
        public Mesh Walls { get; }
        public Mesh Panes { get; }

        public static Vector3 Place(GeoConverter geo) => geo.ToWorld(Lon, Lat);

        public static bool Includes(Building building, GeoConverter geo) =>
            building.Height > 10 && Array.Exists(building.Footprint, p => (geo.ToWorld(p[0], p[1]) - Place(geo)).magnitude < Radius);

        /// <param name="isHidden">True for a wall, given by its two ends, that touches another building.</param>
        /// <param name="junction">The base closest to this point carries the sign.</param>
        public TwinCenter(List<(List<Vector2> outline, float height)> buildings, Func<Vector2, Vector2, bool> isHidden, Vector2 junction)
        {
            List<Vector2> signed = null;
            foreach ((List<Vector2> outline, float height) in buildings)
                if (height < TowerHeight && (signed == null || Distance(outline, junction) < Distance(signed, junction))) signed = outline;
            foreach ((List<Vector2> outline, float height) in buildings)
                if (height > TowerHeight) AddTower(WithoutStraightCorners(outline), height);
                else AddBase(outline, height, isHidden, outline == signed);
            Walls = MeshData.Combine("Twin Center", cladding, metal, roof);
            Walls.RecalculateTangents();
            Panes = MeshData.Combine("Twin Center panes", curtain, shops, sign, glow);
        }

        static float Distance(List<Vector2> outline, Vector2 point)
        {
            float shortest = float.MaxValue;
            foreach (Vector2 p in outline) shortest = Mathf.Min(shortest, (p - point).magnitude);
            return shortest;
        }

        /// <summary>The map has points in the middle of straight walls: no pillar there.</summary>
        static List<Vector2> WithoutStraightCorners(List<Vector2> outline)
        {
            var corners = new List<Vector2>();
            for (int i = 0; i < outline.Count; i++)
            {
                Vector2 before = outline[i] - outline[(i + outline.Count - 1) % outline.Count], after = outline[(i + 1) % outline.Count] - outline[i];
                if (Vector2.Angle(before, after) > 10) corners.Add(outline[i]);
            }
            return corners;
        }

        void AddCurtain(float x0, float x1, float y0, float y1, float z)
        {
            float shift = faces++ * 0.28125f;          // a whole number of panes, so that no two faces are the same
            Picture(curtain, x0, x1, y0, y1, z, new Rect(shift, y0 / CurtainHeight, (x1 - x0) / CurtainWidth, (y1 - y0) / CurtainHeight));
        }

        void AddTower(List<Vector2> outline, float height)
        {
            const float pillar = 1.3f, band = 0.7f;
            float top = height - Crown;
            for (int i = 0; i < outline.Count; i++)
            {
                float length = StartWall(outline[i], outline[(i + 1) % outline.Count]), middle = length / 2;
                AddCurtain(0, length, 0, top, 0);
                // light pillars at the corners and in the middle, thin fins between them
                Box(cladding, -0.35f, pillar, 0, height, 0, 0.35f);
                Box(cladding, length - pillar, length + 0.35f, 0, height, 0, 0.35f);
                Box(cladding, middle - 0.5f, middle + 0.5f, 0, height, 0, 0.55f);
                int fins = Mathf.RoundToInt(length / 3);
                for (int fin = 1; fin < fins; fin++)
                {
                    float x = length * fin / fins;
                    if (Mathf.Abs(x - middle) > 0.8f) Box(metal, x - 0.05f, x + 0.05f, 0, top, 0, 0.22f);
                }
                // crown: dark behind, vertical blades in front, a line of light below
                Panel(metal, 0, length, top, height, 0);
                Panel(metal, length, 0, top, height, 0);
                Box(cladding, 0, length, top - band, top, 0, 0.3f);
                Box(glow, pillar, length - pillar, top + 0.05f, top + 0.3f, 0, 0.25f);
                Box(cladding, 0, length, height - 0.5f, height, -0.4f, 0.35f);
                for (float x = pillar + 0.4f; x < length - pillar; x += 0.8f) Box(cladding, x, x + 0.16f, top + 0.3f, height - 0.5f, 0.05f, 0.3f);
            }
            roof.AddFlatPolygon(outline, height - 3, metric: true);
        }

        void AddBase(List<Vector2> outline, float height, Func<Vector2, Vector2, bool> isHidden, bool signed)
        {
            int longest = -1;
            for (int i = 0; i < outline.Count; i++)
                if (!isHidden(outline[i], outline[(i + 1) % outline.Count]) && (longest < 0 || Length(outline, i) > Length(outline, longest))) longest = i;
            for (int i = 0; i < outline.Count; i++)
            {
                float length = StartWall(outline[i], outline[(i + 1) % outline.Count]);
                if (isHidden(outline[i], outline[(i + 1) % outline.Count]))
                {
                    Panel(cladding, 0, length, 0, height, 0);
                    continue;
                }
                int count = Mathf.Max(1, Mathf.RoundToInt(length / ShopWidth));
                float width = length / count;
                for (int shop = 0; shop < count; shop++)
                {
                    float x = shop * width;
                    Picture(shops, x, x + width, 0.4f, ShopHeight, 0, new Rect(((shop + i) % 4) / 4f, 0, 0.25f, 1));
                    Box(cladding, x - 0.3f, x + 0.3f, 0, ShopHeight, 0, 0.4f);
                    // one light panel out of four breaks the glass of the first floors
                    if ((shop + i) % 4 == 2 && count > 3) Box(cladding, x + 0.2f, x + width - 0.2f, ShopHeight + 1.2f, height - 1.2f, 0, 0.18f);
                }
                Panel(metal, 0, length, 0, 0.4f, 0.02f);
                Box(cladding, 0, length, ShopHeight, ShopHeight + 0.8f, 0, 0.9f);
                AddCurtain(0, length, ShopHeight + 0.8f, height - 0.8f, 0);
                Box(cladding, 0, length, height - 0.8f, height, -0.3f, 0.35f);
                Box(glow, 0.3f, length - 0.3f, ShopHeight - 0.1f, ShopHeight, 0.4f, 0.8f);
                if (signed && i == longest) AddSign(length, height);
            }
            roof.AddFlatPolygon(outline, height - 0.6f, metric: true);
        }

        void AddSign(float length, float height)
        {
            // at the start of the wall: from the junction, the office tower hides the other end
            float half = Mathf.Min(11, length / 2 - 1), middle = Mathf.Min(length / 2, half + 3), size = half * 2 * 160 / 1024;
            Box(metal, middle - half - 0.15f, middle + half + 0.15f, height - 0.1f, height + size + 0.2f, 0, 0.5f);
            Panel(metal, middle + half + 0.15f, middle - half - 0.15f, height, height + size + 0.2f, 0);
            Picture(sign, middle - half, middle + half, height + 0.05f, height + 0.05f + size, 0.52f, new Rect(0, 0, 1, 1));
        }

        static float Length(List<Vector2> outline, int i) => (outline[(i + 1) % outline.Count] - outline[i]).magnitude;
    }
}
