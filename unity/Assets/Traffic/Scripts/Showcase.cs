using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace Traffic
{
    /// <summary>
    /// The one junction shown in detail: markings, pavements, traffic light masts, street lamps, palm trees and facades.
    /// Nothing here has any effect on the traffic. In a city without this junction, nothing is added.
    /// </summary>
    public class Showcase
    {
        // Boulevard Mohamed Zerktouni x Boulevard Brahim Roudani, Casablanca: the busiest lights of the simulation
        const double Lon = -7.629656, Lat = 33.585537;
        const float BuildingRadius = 190;
        const float DetailDistance = 165;           // metres from the camera, more than the corner building in the first view; beyond, the light version
        const float ShopLightRadius = 90;
        const int MaxShopLights = 24;
        const float LampHeight = 8, HeadHeight = 5.7f, LensGap = 0.38f;

        readonly Transform root;
        readonly TrafficMaterials materials;
        readonly GeoConverter geo;
        readonly CityMap map;
        readonly Dictionary<int, (Vector3 position, Quaternion rotation)> heads = new Dictionary<int, (Vector3, Quaternion)>();
        readonly List<Light> lamps = new List<Light>();
        readonly List<MeshRenderer> panes = new List<MeshRenderer>();
        MeshRenderer bulbs, twinPanes;
        int shopLights;
        bool night;

        public Vector3 Centre { get; }
        public StreetPlan Plan { get; private set; }

        Showcase(CityMap map, GeoConverter geo, Transform city, TrafficMaterials materials)
        {
            this.map = map;
            this.geo = geo;
            this.materials = materials;
            Centre = geo.ToWorld(Lon, Lat);
            root = new GameObject("Showcase").transform;
            root.SetParent(city, false);
        }

        /// <summary>Null when the junction is not in this city.</summary>
        public static Showcase Create(CityMap map, GeoConverter geo, Transform city, TrafficMaterials materials)
        {
            Vector3 centre = geo.ToWorld(Lon, Lat);
            foreach (double[][] junction in map.Junctions)
                if ((geo.ToWorld(junction[0][0], junction[0][1]) - centre).magnitude < 60) return new Showcase(map, geo, city, materials);
            return null;
        }

        /// <summary>The detailed buildings replace the plain blocks here.</summary>
        public bool Includes(Building building) =>
            TwinCenter.Includes(building, geo) || Array.Exists(building.Footprint, p => (geo.ToWorld(p[0], p[1]) - Centre).magnitude < BuildingRadius);

        public void BuildBuildings()
        {
            Building model = ClosestLargeBuilding();
            var centre = new Vector2(Centre.x, Centre.z);
            var streets = new RoadPicker(map, geo);
            var all = new List<(Building building, List<Vector2> outline)>();
            foreach (Building building in map.Buildings)
                if (CityMeshes.TryGetOutline(building.Footprint, geo, out List<Vector2> outline) && (outline[0] - centre).magnitude < BuildingRadius * 3)
                    all.Add((building, outline));
            MeshData paving = new MeshData(), edge = new MeshData();
            var twin = new List<(List<Vector2> outline, float height)>();
            for (int i = 0; i < all.Count; i++)
            {
                (Building building, List<Vector2> outline) = all[i];
                if (!Includes(building)) continue;
                bool isModel = building == model;
                if (TwinCenter.Includes(building, geo)) twin.Add((outline, building.Height));
                else AddDetailedBuilding(outline, building.Height, isModel ? BuildingStyle.Corner : BuildingStyle.Draw(i, building.Height), SideOf, isModel ? outline.Count + 5 : i);
                // paved all around, a step above the road: the closest lane is further than this
                const float top = 0.34f;
                List<Vector2> outer = DetailedBuilding.Offset(outline, isModel ? 2.4f : 1.4f);
                paving.AddFlatPolygon(outer, top, metric: true);
                edge.AddWalls(outer, top);
            }
            if (twin.Count > 0) AddTwinCenter(twin, (from, to) => SideOf(from, to) == WallSide.Blind);
            Add("Paving", paving.ToMesh("Paving"), materials.Pavement);
            Add("Paving edge", edge.ToMesh("Paving edge"), materials.Kerb);

            WallSide SideOf(Vector2 from, Vector2 to)
            {
                Vector2 d = (to - from).normalized, outwards = new Vector2(d.y, -d.x);
                foreach (float part in new[] { 0.2f, 0.5f, 0.8f })
                    if (all.Exists(other => Contains(other.outline, Vector2.Lerp(from, to, part) + outwards * 0.8f))) return WallSide.Blind;
                return streets.Find((from + to) / 2 + outwards * 9, 6, out _) != null ? WallSide.Street : WallSide.Back;
            }
        }

        void AddTwinCenter(List<(List<Vector2> outline, float height)> buildings, Func<Vector2, Vector2, bool> isHidden)
        {
            var twin = new TwinCenter(buildings, isHidden, new Vector2(Centre.x, Centre.z));
            Add("Twin Center", twin.Walls, null).sharedMaterials = materials.TwinCenterParts;
            twinPanes = Add("Twin Center panes", twin.Panes, null);
            twinPanes.sharedMaterials = materials.TwinCenterPanes(night);
        }

        /// <summary>The corner building, with the large sign and the long balconies.</summary>
        Building ClosestLargeBuilding()
        {
            Building closest = null;
            float shortest = 40;
            foreach (Building building in map.Buildings)
                foreach (double[] p in building.Footprint)
                {
                    float distance = (geo.ToWorld(p[0], p[1]) - Centre).magnitude;
                    if (building.Height < 15 || distance >= shortest) continue;
                    shortest = distance;
                    closest = building;
                }
            return closest;
        }

        /// <summary>Two versions of the same building: every detail nearby, a light one further away.</summary>
        void AddDetailedBuilding(List<Vector2> outline, float height, BuildingStyle style, Func<Vector2, Vector2, WallSide> sideOf, int seed)
        {
            var centre = new Vector2(Centre.x, Centre.z);
            var levels = new LOD[2];
            var group = new GameObject("Building", typeof(LODGroup)).GetComponent<LODGroup>();
            group.transform.SetParent(root, false);
            for (int level = 0; level < 2; level++)
            {
                var details = new DetailedBuilding(outline, height, style, sideOf, centre, seed, simple: level == 1);
                MeshRenderer walls = Add("Walls", details.Mesh, null), view = Add("Panes", details.Panes, null);
                walls.sharedMaterials = materials.BuildingParts(style);
                view.shadowCastingMode = ShadowCastingMode.Off;
                view.sharedMaterials = materials.BuildingPanes(night);
                panes.Add(view);
                walls.transform.SetParent(group.transform, false);
                view.transform.SetParent(group.transform, false);
                levels[level] = new LOD(level == 0 ? 0.5f : 0, new Renderer[] { walls, view });
                if (level == 0)
                    foreach (Vector3 place in details.ShopLights)
                        if (shopLights < MaxShopLights && (place - Centre).magnitude < ShopLightRadius) AddShopLight(place);
            }
            group.SetLODs(levels);
            group.RecalculateBounds();
            // share of the screen height taken by the building at this distance, as Unity counts it
            float share = group.size * QualitySettings.lodBias / (2 * DetailDistance * Mathf.Tan(Camera.main.fieldOfView / 2 * Mathf.Deg2Rad));
            levels[0].screenRelativeTransitionHeight = Mathf.Min(share, 0.98f);
            group.SetLODs(levels);
        }

        static bool Contains(List<Vector2> outline, Vector2 point)
        {
            bool inside = false;
            for (int i = 0, j = outline.Count - 1; i < outline.Count; j = i++)
            {
                Vector2 a = outline[i], b = outline[j];
                if (a.y > point.y != b.y > point.y && point.x < (b.x - a.x) * (point.y - a.y) / (b.y - a.y) + a.x) inside = !inside;
            }
            return inside;
        }

        void AddShopLight(Vector3 place)
        {
            shopLights++;
            var lamp = new GameObject("Shop light", typeof(Light)).GetComponent<Light>();
            lamp.transform.SetParent(root, false);
            lamp.transform.position = place;
            lamp.type = LightType.Point;
            lamp.range = 9;
            lamp.intensity = 7;
            lamp.color = new Color(1, 0.84f, 0.62f);
            lamp.shadows = LightShadows.None;
            lamp.enabled = night;
            lamps.Add(lamp);
        }

        /// <summary>The masts stand where the server says the lights are, so the first frame is needed.</summary>
        public void BuildStreet(LightState[] lights)
        {
            Plan = new StreetPlan(map, geo, new Vector2(Centre.x, Centre.z), lights);
            // flat layers, one above the other: pavement, kerb, then the junctions and roads of the city, then paint
            MeshData pavement = new MeshData(), kerb = new MeshData(), paint = new MeshData();
            foreach (StreetPlan.Street street in Plan.Streets)
            {
                foreach (List<Vector2> part in Plan.NearParts(street, 0))
                {
                    pavement.AddRibbon(part, street.Width + 7.5f, 0.04f);
                    kerb.AddRibbon(part, street.Width + 1, 0.07f);
                }
                AddMarkings(paint, street);
            }
            foreach (List<Vector2> junction in Plan.Junctions)
            {
                List<Vector2> loop = new List<Vector2>(junction) { junction[0] };
                pavement.AddRibbon(loop, 7.5f, 0.04f);
                kerb.AddRibbon(loop, 1, 0.07f);
            }
            foreach (StreetPlan.Approach approach in Plan.Approaches)
                paint.AddRibbon(Line(approach.Street.End - approach.Direction * 0.45f, approach.Right, approach.Street.Width - 0.3f), 0.5f, 0.24f);
            foreach (StreetPlan.Crossing crossing in Plan.Crossings) AddCrossing(paint, crossing);

            MeshData metal = new MeshData(), boxes = new MeshData(), bulb = new MeshData(), trunks = new MeshData(), leaves = new MeshData();
            foreach (StreetPlan.Approach approach in Plan.Approaches) AddMast(metal, boxes, approach);
            foreach ((Vector2 position, Vector2 toRoad) in Plan.Lamps) AddLamp(metal, bulb, position, toRoad);
            foreach (Vector2 tree in Plan.Trees) AddPalm(trunks, leaves, tree);
            Add("Pavement", pavement.ToMesh("Pavement"), materials.Pavement);
            Add("Kerb", kerb.ToMesh("Kerb"), materials.Kerb);
            Add("Markings", paint.ToMesh("Markings"), materials.Paint);
            Add("Masts", metal.ToMesh("Masts"), materials.Metal);
            Add("Light boxes", boxes.ToMesh("Light boxes"), materials.LightBox);
            bulbs = Add("Lamps", bulb.ToMesh("Lamps"), materials.LampOff);
            Add("Trunks", trunks.ToMesh("Trunks"), materials.Trunk);
            Add("Leaves", leaves.ToMesh("Leaves"), materials.Leaves);
            ShowNight();
        }

        public void SetNight(bool value)
        {
            if (night == value) return;
            night = value;
            ShowNight();
        }

        void ShowNight()
        {
            foreach (MeshRenderer view in panes) view.sharedMaterials = materials.BuildingPanes(night);
            if (twinPanes != null) twinPanes.sharedMaterials = materials.TwinCenterPanes(night);
            if (bulbs != null) bulbs.sharedMaterial = night ? materials.LampOn : materials.LampOff;
            foreach (Light lamp in lamps) lamp.enabled = night;
        }

        /// <summary>Place of the lit lens of a light of this junction: red on top, green below.</summary>
        public bool TryGetLens(int light, char state, out Vector3 position, out Quaternion rotation)
        {
            bool found = heads.TryGetValue(light, out (Vector3 position, Quaternion rotation) head);
            int row = state == 'G' || state == 'g' ? -1 : state == 'y' || state == 'Y' || state == 'u' ? 0 : 1;
            position = head.position + Vector3.up * (row * LensGap);
            rotation = head.rotation;
            return found;
        }

        static List<Vector2> Line(Vector2 centre, Vector2 along, float length) =>
            new List<Vector2> { centre - along * (length / 2), centre + along * (length / 2) };

        void AddMarkings(MeshData paint, StreetPlan.Street street)
        {
            const float height = 0.23f, thickness = 0.14f, dash = 3, period = 7.5f, solidEnd = 18;
            foreach (float side in new[] { -1f, 1f })
                foreach (List<Vector2> part in Plan.NearParts(street, side * (street.Width / 2 - 0.15f))) paint.AddRibbon(part, thickness, height);
            bool stops = Plan.Approaches.Exists(a => a.Street == street);
            for (int lane = 1; lane < street.Road.Lanes; lane++)
            {
                float left = street.Width / 2 - lane * CityMeshes.LaneWidth;
                for (float s = 0; s < street.Length - 0.5f; s += period)
                {
                    float end = Mathf.Min(s + dash, street.Length);
                    if (stops && s + period > street.Length - solidEnd) end = street.Length;
                    Vector2 a = StreetPlan.PointAt(street.Path, s, out Vector2 da), b = StreetPlan.PointAt(street.Path, end, out Vector2 db);
                    if ((a - Plan.Centre).magnitude > StreetPlan.Radius) continue;
                    a += new Vector2(-da.y, da.x) * left;
                    b += new Vector2(-db.y, db.x) * left;
                    paint.AddRibbon(new List<Vector2> { a, b }, thickness, height);
                    if (end >= street.Length) break;
                }
            }
        }

        static void AddCrossing(MeshData paint, StreetPlan.Crossing crossing)
        {
            var side = new Vector2(-crossing.Direction.y, crossing.Direction.x);
            for (float x = -crossing.Width / 2 + 0.5f; x < crossing.Width / 2; x += 1)
                paint.AddRibbon(Line(crossing.Centre + side * x, crossing.Direction, 3), 0.5f, 0.24f);
        }

        void AddMast(MeshData metal, MeshData boxes, StreetPlan.Approach approach)
        {
            Vector3 forward = Ground(approach.Direction), right = Ground(approach.Right);
            Vector3 stop = Ground(approach.Street.End) + forward * 0.4f;
            Vector3 foot = stop + right * (approach.Street.Width / 2 + 0.8f);
            const float top = HeadHeight + 0.75f;
            // several lights on the same lane (straight on, left...) hang side by side
            var perLane = new Dictionary<int, int>();
            var used = new Dictionary<int, int>();
            foreach ((int _, float offset) in approach.Heads)
            {
                int lane = Mathf.RoundToInt(offset);
                perLane[lane] = perLane.TryGetValue(lane, out int n) ? n + 1 : 1;
            }
            float leftmost = float.MaxValue;
            Quaternion facing = Quaternion.LookRotation(-forward);
            foreach ((int light, float offset) in approach.Heads)
            {
                int lane = Mathf.RoundToInt(offset);
                used.TryGetValue(lane, out int rank);
                used[lane] = rank + 1;
                float x = offset + (rank - (perLane[lane] - 1) / 2f) * 0.75f;
                leftmost = Mathf.Min(leftmost, x);
                Vector3 centre = stop + right * x + Vector3.up * HeadHeight;
                boxes.AddBox(centre, new Vector3(0.45f, 1.3f, 0.3f), facing);
                heads[light] = (centre - forward * 0.17f, facing);
            }
            metal.AddCylinder(foot, foot + Vector3.up * top, 0.12f, 0.09f, 8);
            metal.AddCylinder(foot + Vector3.up * top, stop + right * (leftmost - 0.3f) + Vector3.up * top, 0.08f, 0.05f, 6);
        }

        void AddLamp(MeshData metal, MeshData bulb, Vector2 position, Vector2 toRoad)
        {
            Vector3 foot = Ground(position), top = foot + Vector3.up * LampHeight, inwards = Ground(toRoad), head = top + inwards * 1.8f;
            metal.AddCylinder(foot, top, 0.12f, 0.07f, 8);
            metal.AddCylinder(top, head + Vector3.up * 0.25f, 0.06f, 0.05f, 6);
            Quaternion turn = Quaternion.LookRotation(inwards);
            metal.AddBox(head + Vector3.up * 0.25f, new Vector3(0.35f, 0.12f, 0.9f), turn);
            bulb.AddBox(head + Vector3.up * 0.17f, new Vector3(0.28f, 0.06f, 0.75f), turn);
            var lamp = new GameObject("Street lamp", typeof(Light)).GetComponent<Light>();
            lamp.transform.SetParent(root, false);
            lamp.transform.SetPositionAndRotation(head, Quaternion.LookRotation(Vector3.down + inwards * 0.45f, inwards));
            lamp.type = LightType.Spot;
            lamp.spotAngle = 140;
            lamp.innerSpotAngle = 60;
            lamp.range = 26;
            lamp.intensity = 130;
            lamp.color = new Color(1, 0.8f, 0.55f);
            lamp.shadows = LightShadows.None;
            lamps.Add(lamp);
        }

        static void AddPalm(MeshData trunks, MeshData leaves, Vector2 position)
        {
            // always the same tree at the same place
            float variation = Mathf.Repeat(position.x * 0.37f + position.y * 0.73f, 1);
            Vector3 foot = Ground(position), top = foot + new Vector3(variation - 0.5f, 6 + variation * 2, 0.3f);
            trunks.AddCylinder(foot, top, 0.24f, 0.15f, 7);
            const int count = 11;
            for (int i = 0; i < count; i++)
            {
                Vector3 along = Quaternion.Euler(0, (i + variation) * 360 / count, 0) * Vector3.forward, across = Vector3.Cross(Vector3.up, along);
                Vector3 p0 = top, p1 = top + along * 1.3f + Vector3.up * (0.7f - i % 2 * 0.5f), p2 = top + along * 2.7f + Vector3.up * (-0.5f - i % 2 * 0.6f);
                AddLeaf(leaves, p0, p1, across * 0.12f, across * 0.42f);
                AddLeaf(leaves, p1, p2, across * 0.42f, across * 0.04f);
            }
        }

        static void AddLeaf(MeshData leaves, Vector3 from, Vector3 to, Vector3 halfFrom, Vector3 halfTo)
        {
            leaves.AddFace(default, from - halfFrom, to - halfTo, to + halfTo, from + halfFrom);
            leaves.AddFace(default, from + halfFrom, to + halfTo, to - halfTo, from - halfFrom);
        }

        static Vector3 Ground(Vector2 p) => new Vector3(p.x, 0, p.y);

        MeshRenderer Add(string name, Mesh mesh, Material material)
        {
            var part = new GameObject(name, typeof(MeshFilter), typeof(MeshRenderer));
            part.transform.SetParent(root, false);
            part.GetComponent<MeshFilter>().sharedMesh = mesh;
            var partRenderer = part.GetComponent<MeshRenderer>();
            partRenderer.sharedMaterial = material;
            return partRenderer;
        }
    }
}
