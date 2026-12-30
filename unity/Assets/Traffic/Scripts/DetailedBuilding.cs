using System;
using System.Collections.Generic;
using UnityEngine;

namespace Traffic
{
    /// <summary>
    /// A block of flats of Casablanca with real relief: shops, recessed windows, balconies and a furnished roof.
    /// The footprint and the height are those of the map; everything else is decoration, always the same for a given seed.
    /// </summary>
    public class DetailedBuilding
    {
        const float GroundFloor = 4, FloorHeight = 3.1f, Parapet = 1.1f;            // metres
        const float BayWidth = 3.5f, ShopWidth = 4.6f, CornerMargin = 0.7f;
        const float Recess = 0.22f, BalconyDepth = 1.25f;
        const int RoomsPerRow = 4, ShopImages = 4, SignCount = 8;

        // one part of the mesh per material, in the order of TrafficMaterials.Building
        readonly MeshData wall = new MeshData(), accent = new MeshData(), stone = new MeshData(), frame = new MeshData(), glass = new MeshData(),
            litGlass = new MeshData(), shopGlass = new MeshData(), signs = new MeshData(), shutters = new MeshData(), awnings = new MeshData(),
            roof = new MeshData(), equipment = new MeshData();

        readonly System.Random random;
        readonly List<Vector2> outline;
        readonly float height, floorHeight;
        readonly int floors;
        int nextSign;

        // frame of the wall being built: x along the wall, y up, z towards the street
        Vector3 origin, along, outwards;

        public Mesh Mesh { get; }
        /// <summary>Where the light of the shops falls on the pavement at night.</summary>
        public List<Vector3> ShopLights { get; } = new List<Vector3>();

        /// <param name="facesStreet">Says whether a wall, given by its middle and its direction outwards, is along a street.</param>
        /// <param name="junction">The wall closest to this point gets the long balconies and the large sign.</param>
        public DetailedBuilding(List<Vector2> outline, float height, Func<Vector2, Vector2, bool> facesStreet, Vector2 junction, int seed)
        {
            this.outline = outline;
            this.height = height;
            random = new System.Random(seed);
            nextSign = random.Next(SignCount);
            floors = Mathf.Max(1, Mathf.RoundToInt((height - GroundFloor - Parapet) / FloorHeight));
            floorHeight = (height - GroundFloor - Parapet) / floors;

            int front = 0;
            for (int i = 0; i < outline.Count; i++)
                if (DistanceToMiddle(i, junction) < DistanceToMiddle(front, junction) && Length(i) > 6) front = i;
            for (int i = 0; i < outline.Count; i++)
            {
                Vector2 p = outline[i], d = (outline[(i + 1) % outline.Count] - p).normalized, middle = Middle(i);
                origin = new Vector3(p.x, 0, p.y);
                along = new Vector3(d.x, 0, d.y);
                outwards = new Vector3(d.y, 0, -d.x);
                bool street = i == front || Length(i) > 5 && facesStreet(middle, new Vector2(d.y, -d.x));
                AddGroundFloor(Length(i), street);
                AddFloors(Length(i), street, i == front);
                Panel(wall, 0, Length(i), GroundFloor + floors * floorHeight, height, 0);
                if (i == front) AddLargeSign(Length(i));
            }
            AddLedge(stone, GroundFloor - 0.28f, GroundFloor, 0.32f);
            for (int floor = 1; floor <= floors; floor++) AddLedge(wall, GroundFloor + floor * floorHeight - 0.1f, GroundFloor + floor * floorHeight + 0.04f, 0.07f);
            AddLedge(wall, height - 0.16f, height, 0.14f);
            AddRoof();
            Mesh = MeshData.Combine("Detailed building", wall, accent, stone, frame, glass, litGlass, shopGlass, signs, shutters, awnings, roof, equipment);
            Mesh.RecalculateTangents();         // needed by the relief of the plaster
        }

        // ---------- outline ----------
        float Length(int i) => (outline[(i + 1) % outline.Count] - outline[i]).magnitude;
        Vector2 Middle(int i) => (outline[(i + 1) % outline.Count] + outline[i]) / 2;
        float DistanceToMiddle(int i, Vector2 point) => (Middle(i) - point).magnitude;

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

        // ---------- shapes in the frame of the wall ----------
        Vector3 At(float x, float y, float z) => origin + along * x + Vector3.up * y + outwards * z;

        void Panel(MeshData mesh, float x0, float x1, float y0, float y1, float z)
        {
            if (x1 - x0 > 0.001f && y1 - y0 > 0.001f) mesh.AddSurface(At(x0, y0, z), At(x0, y1, z), At(x1, y1, z), At(x1, y0, z));
        }

        void Picture(MeshData mesh, float x0, float x1, float y0, float y1, float z, Rect image) =>
            mesh.AddImage(At(x0, y0, z), At(x0, y1, z), At(x1, y1, z), At(x1, y0, z), image);

        void Box(MeshData mesh, float x0, float x1, float y0, float y1, float z0, float z1)
        {
            Panel(mesh, x0, x1, y0, y1, z1);
            mesh.AddSurface(At(x0, y1, z1), At(x0, y1, z0), At(x1, y1, z0), At(x1, y1, z1));
            mesh.AddSurface(At(x0, y0, z0), At(x0, y0, z1), At(x1, y0, z1), At(x1, y0, z0));
            mesh.AddSurface(At(x0, y0, z0), At(x0, y1, z0), At(x0, y1, z1), At(x0, y0, z1));
            mesh.AddSurface(At(x1, y0, z1), At(x1, y1, z1), At(x1, y1, z0), At(x1, y0, z0));
        }

        /// <summary>A wall with a hole, and the four sides of the hole.</summary>
        void WallAround(MeshData mesh, float x0, float x1, float y0, float y1, float left, float right, float bottom, float top, float depth)
        {
            Panel(mesh, x0, x1, y0, bottom, 0);
            Panel(mesh, x0, x1, top, y1, 0);
            Panel(mesh, x0, left, bottom, top, 0);
            Panel(mesh, right, x1, bottom, top, 0);
            mesh.AddSurface(At(left, bottom, 0), At(left, bottom, -depth), At(right, bottom, -depth), At(right, bottom, 0));
            mesh.AddSurface(At(left, top, -depth), At(left, top, 0), At(right, top, 0), At(right, top, -depth));
            mesh.AddSurface(At(left, bottom, 0), At(left, top, 0), At(left, top, -depth), At(left, bottom, -depth));
            mesh.AddSurface(At(right, bottom, -depth), At(right, top, -depth), At(right, top, 0), At(right, bottom, 0));
        }

        /// <summary>Frame with vertical bars, in front of a glass at this depth.</summary>
        void AddFrame(float left, float right, float bottom, float top, float depth, int panes)
        {
            const float w = 0.07f;
            Box(frame, left, right, bottom, bottom + w, -depth, -depth + 0.05f);
            Box(frame, left, right, top - w, top, -depth, -depth + 0.05f);
            for (int i = 0; i <= panes; i++)
            {
                float x = Mathf.Lerp(left, right - w, (float)i / panes);
                Box(frame, x, x + w, bottom, top, -depth, -depth + 0.05f);
            }
        }

        // ---------- ground floor ----------
        void AddGroundFloor(float length, bool street)
        {
            if (!street)
            {
                Panel(stone, 0, length, 0, GroundFloor, 0);
                return;
            }
            int count = Mathf.Max(1, Mathf.RoundToInt(length / ShopWidth)), entrance = count > 2 ? random.Next(count) : -1;
            float width = length / count;
            for (int i = 0; i < count; i++)
            {
                const float depth = 0.45f, top = 3;
                float x0 = i * width, x1 = x0 + width, left = x0 + 0.35f, right = x1 - 0.35f;
                WallAround(stone, x0, x1, 0, GroundFloor, left, right, 0.02f, top, depth);
                if (i == entrance)
                {
                    // door of the flats: narrow, with stone on both sides
                    float middle = (left + right) / 2;
                    Panel(accent, left, middle - 0.9f, 0, top, -depth);
                    Panel(accent, middle + 0.9f, right, 0, top, -depth);
                    Picture(litGlass, middle - 0.9f, middle + 0.9f, 0, top, -depth, Room(random.Next(RoomsPerRow * RoomsPerRow)));
                    AddFrame(middle - 0.9f, middle + 0.9f, 0, top, depth, 2);
                    continue;
                }
                Panel(stone, left, right, 0, 0.4f, -depth + 0.02f);
                Picture(shopGlass, left, right, 0.4f, top, -depth, new Rect(random.Next(ShopImages) / (float)ShopImages, 0, 1f / ShopImages, 1));
                AddFrame(left, right, 0.4f, top, depth, Mathf.Max(2, Mathf.RoundToInt((right - left) / 1.3f)));
                AddSign(left, right, top + 0.04f, nextSign++ % SignCount);
                if (random.NextDouble() < 0.5) AddAwning(left, right, top - 0.05f);
                if (i % 2 == 0) ShopLights.Add(At((left + right) / 2, 2.2f, 2));
            }
        }

        void AddSign(float left, float right, float bottom, int sign)
        {
            const float signHeight = 0.62f;
            float middle = (left + right) / 2, half = Mathf.Min((right - left) / 2, signHeight * 2);
            Box(frame, left, right, bottom, bottom + signHeight, 0, 0.1f);
            Picture(signs, middle - half, middle + half, bottom + 0.02f, bottom + signHeight - 0.02f, 0.11f, new Rect(sign % 2 * 0.5f, 1 - (sign / 2 + 1) / 8f, 0.5f, 1 / 8f));
        }

        void AddAwning(float left, float right, float top)
        {
            const float depth = 1.3f, fall = 0.55f, edge = 0.2f;
            Vector3 a = At(left, top, 0.02f), b = At(right, top, 0.02f), c = At(right, top - fall, depth), d = At(left, top - fall, depth), low = Vector3.down * edge;
            var cloth = new Vector2((random.Next(4) + 0.5f) / 4, 0.5f);
            awnings.AddFace(cloth, d, a, b, c);
            awnings.AddFace(cloth, d, c, b, a);
            awnings.AddFace(cloth, d + low, d, c, c + low);
            awnings.AddFace(cloth, c + low, c, d, d + low);
        }

        // ---------- floors ----------
        void AddFloors(float length, bool street, bool front)
        {
            int bays = Mathf.FloorToInt((length - CornerMargin * 2) / BayWidth + 0.35f);
            if (bays < 1)
            {
                Panel(wall, 0, length, GroundFloor, GroundFloor + floors * floorHeight, 0);
                return;
            }
            float width = (length - CornerMargin * 2) / bays;
            for (int floor = 0; floor < floors; floor++)
            {
                float y = GroundFloor + floor * floorHeight;
                Panel(wall, 0, CornerMargin, y, y + floorHeight, 0);
                Panel(wall, length - CornerMargin, length, y, y + floorHeight, 0);
                for (int bay = 0; bay < bays; bay++)
                {
                    float x = CornerMargin + bay * width;
                    // same column of balconies on every floor, placed symmetrically
                    bool balcony = front || street && (bays < 3 || Mathf.Min(bay, bays - 1 - bay) % 2 == 1);
                    if (balcony) AddBalconyBay(x, x + width, y, !front);
                    else AddWindowBay(x, x + width, y, !street);
                }
                if (front) AddBalcony(CornerMargin, length - CornerMargin, y);
            }
        }

        void AddWindowBay(float x0, float x1, float y, bool back)
        {
            float middle = (x0 + x1) / 2, half = back ? 0.65f : 0.95f, bottom = y + 0.95f, top = y + 2.5f;
            WallAround(wall, x0, x1, y, y + floorHeight, middle - half, middle + half, bottom, top, Recess);
            AddWindow(middle - half, middle + half, bottom, top, back ? 1 : 2);
            Box(stone, middle - half - 0.08f, middle + half + 0.08f, bottom - 0.08f, bottom, 0, 0.1f);
            if (random.NextDouble() < (back ? 0.35 : 0.14)) AddAirConditioner(middle + half + 0.15f, bottom - 0.75f, x1 - 0.05f);
        }

        void AddBalconyBay(float x0, float x1, float y, bool own)
        {
            float middle = (x0 + x1) / 2, half = Mathf.Min(1.25f, (x1 - x0) / 2 - 0.3f);
            WallAround(accent, x0, x1, y, y + floorHeight, middle - half, middle + half, y + 0.08f, y + 2.5f, Recess);
            AddWindow(middle - half, middle + half, y + 0.08f, y + 2.5f, 2);
            if (own) AddBalcony(x0 + 0.12f, x1 - 0.12f, y);
        }

        /// <summary>Glass, frame and rolling shutter. About one room out of three is lit at night.</summary>
        void AddWindow(float left, float right, float bottom, float top, int panes)
        {
            Picture(random.NextDouble() < 0.36 ? litGlass : glass, left, right, bottom, top, -Recess, Room(random.Next(RoomsPerRow * RoomsPerRow)));
            AddFrame(left, right, bottom, top, Recess, panes);
            double choice = random.NextDouble();
            float closed = choice < 0.45 ? 0.07f : choice < 0.7 ? 0.3f : choice < 0.88 ? 0.55f : 1;
            float low = Mathf.Lerp(top, bottom, closed);
            const float slat = 0.11f;
            for (float y = top; y > low + 0.02f; y -= slat)       // slats, slightly leaning
            {
                float next = Mathf.Max(low, y - slat);
                shutters.AddSurface(At(left, next, -Recess + 0.09f), At(left, y, -Recess + 0.065f), At(right, y, -Recess + 0.065f), At(right, next, -Recess + 0.09f));
            }
        }

        static Rect Room(int number) => new Rect(number % RoomsPerRow / (float)RoomsPerRow, number / RoomsPerRow / (float)RoomsPerRow, 1f / RoomsPerRow, 1f / RoomsPerRow);

        void AddBalcony(float x0, float x1, float y)
        {
            const float thick = 0.1f, solid = 0.5f, rail = 1.02f;
            float z = BalconyDepth;
            Box(wall, x0, x1, y - 0.1f, y + 0.06f, 0, z);
            Box(wall, x0, x1, y + 0.06f, y + solid, z - thick, z);
            Box(wall, x0, x0 + thick, y + 0.06f, y + solid, 0, z - thick);
            Box(wall, x1 - thick, x1, y + 0.06f, y + solid, 0, z - thick);
            foreach (float h in new[] { solid + 0.16f, solid + 0.32f, rail })
            {
                Box(frame, x0, x1, y + h - 0.02f, y + h + 0.02f, z - 0.07f, z - 0.03f);
                Box(frame, x0 + 0.03f, x0 + 0.07f, y + h - 0.02f, y + h + 0.02f, 0, z - 0.07f);
                Box(frame, x1 - 0.07f, x1 - 0.03f, y + h - 0.02f, y + h + 0.02f, 0, z - 0.07f);
            }
            int posts = Mathf.Max(1, Mathf.RoundToInt((x1 - x0) / 1.5f));
            for (int i = 0; i <= posts; i++)
            {
                float x = Mathf.Lerp(x0 + 0.03f, x1 - 0.07f, (float)i / posts);
                Box(frame, x, x + 0.04f, y + solid, y + rail, z - 0.07f, z - 0.03f);
            }
        }

        void AddAirConditioner(float x, float y, float limit)
        {
            if (x + 0.8f > limit) x = limit - 0.8f;
            Box(equipment, x, x + 0.8f, y, y + 0.55f, 0.06f, 0.36f);
            Box(frame, x + 0.08f, x + 0.5f, y + 0.07f, y + 0.48f, 0.36f, 0.37f);
        }

        void AddLargeSign(float length)
        {
            float half = Mathf.Min(length / 2 - 0.4f, 4.5f), middle = length / 2, bottom = height + 0.5f, top = bottom + half;
            Box(frame, middle - half - 0.1f, middle + half + 0.1f, bottom - 0.1f, top + 0.1f, -0.75f, -0.5f);
            Picture(signs, middle - half, middle + half, bottom, top, -0.49f, new Rect(0, 0, 1, 0.5f));
            foreach (float x in new[] { middle - half * 0.7f, middle, middle + half * 0.7f })
            {
                Box(frame, x - 0.06f, x + 0.06f, height - Parapet, top, -0.9f, -0.75f);
                equipment.AddCylinder(At(x, height - Parapet, -3), At(x, top - 0.6f, -0.85f), 0.05f, 0.05f, 5);
            }
        }

        // ---------- around and above ----------
        /// <summary>Projecting band all around the building.</summary>
        void AddLedge(MeshData mesh, float bottom, float top, float depth)
        {
            List<Vector2> outer = Offset(outline, depth);
            for (int i = 0; i < outline.Count; i++)
            {
                int j = (i + 1) % outline.Count;
                Vector3 a = Ground(outline[i]), b = Ground(outline[j]), c = Ground(outer[i]), d = Ground(outer[j]), low = Vector3.up * bottom, high = Vector3.up * top;
                mesh.AddSurface(c + low, c + high, d + high, d + low);
                mesh.AddSurface(c + high, a + high, b + high, d + high);
                mesh.AddSurface(a + low, c + low, d + low, b + low);
            }
        }

        void AddRoof()
        {
            float deck = height - Parapet;
            List<Vector2> inner = Offset(outline, -0.25f);
            roof.AddFlatPolygon(inner, deck, metric: true);
            for (int i = 0; i < outline.Count; i++)
            {
                int j = (i + 1) % outline.Count;
                Vector3 a = Ground(outline[i]), b = Ground(outline[j]), c = Ground(inner[i]), d = Ground(inner[j]), low = Vector3.up * deck, high = Vector3.up * height;
                wall.AddSurface(d + low, d + high, c + high, c + low);
                wall.AddSurface(a + high, c + high, d + high, b + high);
            }
            // machines and tanks on a loose grid, parallel to the first wall and away from the edges
            Quaternion turn = Quaternion.LookRotation(Ground(outline[1] - outline[0]).normalized);
            var free = new List<Vector2>();
            Rect box = Bounds();
            for (float x = box.xMin; x < box.xMax; x += 3.4f)
                for (float y = box.yMin; y < box.yMax; y += 3.4f)
                    if (IsInside(new Vector2(x, y), 2.4f)) free.Add(new Vector2(x, y));
            if (free.Count == 0) return;
            Vector2 stairs = free[free.Count / 2];
            wall.AddMetricBox(Ground(stairs) + Vector3.up * (deck + 1.3f), new Vector3(3.6f, 2.6f, 4.6f), turn);
            wall.AddMetricBox(Ground(stairs) + Vector3.up * (deck + 2.68f), new Vector3(4, 0.16f, 5), turn);
            frame.AddBox(Ground(stairs) + turn * new Vector3(1.8f, 0, 0.8f) + Vector3.up * (deck + 1.05f), new Vector3(0.06f, 2.1f, 0.95f), turn);
            foreach (Vector2 place in free)
            {
                if ((place - stairs).magnitude < 4.6f) continue;
                Vector3 foot = Ground(place + new Vector2(Next(-0.6f, 0.6f), Next(-0.6f, 0.6f))) + Vector3.up * deck;
                double choice = random.NextDouble();
                if (choice < 0.1) AddRoofUnit(foot, turn);
                else if (choice < 0.2) AddTank(foot);
                else if (choice < 0.45) AddDish(foot);
            }
        }

        void AddRoofUnit(Vector3 foot, Quaternion turn)
        {
            equipment.AddMetricBox(foot + Vector3.up * 0.75f, new Vector3(1.1f, 1.1f, 1.7f), turn);
            frame.AddBox(foot + Vector3.up * 0.1f, new Vector3(1.2f, 0.2f, 1.8f), turn);
            frame.AddCylinder(foot + Vector3.up * 1.3f, foot + Vector3.up * 1.36f, 0.42f, 0.42f, 12);
        }

        void AddTank(Vector3 foot)
        {
            frame.AddBox(foot + Vector3.up * 0.25f, new Vector3(1, 0.5f, 1), Quaternion.identity);
            equipment.AddCylinder(foot + Vector3.up * 0.5f, foot + Vector3.up * 1.8f, 0.6f, 0.6f, 14);
            equipment.AddCylinder(foot + Vector3.up * 1.8f, foot + Vector3.up * 2, 0.6f, 0.2f, 14);
        }

        /// <summary>Satellite dish, turned towards the south-east like most of them in Casablanca.</summary>
        void AddDish(Vector3 foot)
        {
            Vector3 top = foot + Vector3.up * 1.1f, aim = Quaternion.Euler(-42, 125 + Next(-8, 8), 0) * Vector3.forward;
            equipment.AddCylinder(foot, top, 0.04f, 0.04f, 6);
            equipment.AddCylinder(top, top + aim * 0.16f, 0.12f, 0.5f, 14);
            frame.AddCylinder(top + aim * 0.16f, top + aim * 0.65f, 0.02f, 0.02f, 4);
        }

        float Next(float from, float to) => Mathf.Lerp(from, to, (float)random.NextDouble());

        Rect Bounds()
        {
            Vector2 min = outline[0], max = outline[0];
            foreach (Vector2 p in outline)
            {
                min = Vector2.Min(min, p);
                max = Vector2.Max(max, p);
            }
            return Rect.MinMaxRect(min.x, min.y, max.x, max.y);
        }

        bool IsInside(Vector2 point, float margin)
        {
            bool inside = false;
            for (int i = 0, j = outline.Count - 1; i < outline.Count; j = i++)
            {
                Vector2 a = outline[i], b = outline[j], d = b - a;
                if (a.y > point.y != b.y > point.y && point.x < d.x * (point.y - a.y) / d.y + a.x) inside = !inside;
                if ((point - a - d * Mathf.Clamp01(Vector2.Dot(point - a, d) / d.sqrMagnitude)).magnitude < margin) return false;
            }
            return inside;
        }

        static Vector3 Ground(Vector2 p) => new Vector3(p.x, 0, p.y);
    }
}
