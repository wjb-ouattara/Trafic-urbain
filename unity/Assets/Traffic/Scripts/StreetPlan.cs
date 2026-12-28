using System.Collections.Generic;
using UnityEngine;

namespace Traffic
{
    /// <summary>
    /// Where things go around the detailed junction: stop lines, crossings, lamps and trees.
    /// Everything is computed from the map and from the traffic lights sent by the server.
    /// </summary>
    public class StreetPlan
    {
        public const float Radius = 130;
        const float ShortRoad = 5;                  // metres: too short to give a reliable direction

        public class Street
        {
            public Road Road;
            public List<Vector2> Path;
            public float Length, Width;
            public Vector2 Start => Path[0];
            public Vector2 End => Path[Path.Count - 1];
        }

        /// <summary>A road arriving at traffic lights.</summary>
        public class Approach
        {
            public Street Street;
            public Vector2 Direction;               // of the traffic
            public Vector2 Right => new Vector2(Direction.y, -Direction.x);
            /// <summary>Position to the right of the road axis of each light, in the order of the server.</summary>
            public readonly List<(int light, float offset)> Heads = new List<(int, float)>();
        }

        public struct Crossing
        {
            public Vector2 Centre, Direction;       // the traffic goes along Direction
            public float Width;
        }

        public readonly Vector2 Centre;
        public readonly List<Street> Streets = new List<Street>();
        public readonly List<Approach> Approaches = new List<Approach>();
        public readonly List<Crossing> Crossings = new List<Crossing>();
        public readonly List<List<Vector2>> Junctions = new List<List<Vector2>>();
        public readonly List<(Vector2 position, Vector2 toRoad)> Lamps = new List<(Vector2, Vector2)>();
        public readonly List<Vector2> Trees = new List<Vector2>();
        readonly List<List<Vector2>> buildings = new List<List<Vector2>>();

        public StreetPlan(CityMap map, GeoConverter geo, Vector2 centre, LightState[] lights)
        {
            Centre = centre;
            foreach (Road road in map.Roads)
            {
                List<Vector2> path = geo.ToGround(road.Path, closed: false);
                if (path.Count < 2 || !path.Exists(IsNear) && !PassesNear(path)) continue;
                Streets.Add(new Street { Road = road, Path = path, Length = LengthOf(path), Width = road.Lanes * CityMeshes.LaneWidth });
            }
            foreach (double[][] junction in map.Junctions)
                if (CityMeshes.TryGetOutline(junction, geo, out List<Vector2> outline) && outline.Exists(IsNear)) Junctions.Add(outline);
            foreach (Building building in map.Buildings)
                if (CityMeshes.TryGetOutline(building.Footprint, geo, out List<Vector2> outline) && outline.Exists(IsNear)) buildings.Add(outline);
            FindApproaches(geo, lights);
            FindCrossings();
            PlaceLampsAndTrees();
        }

        bool IsNear(Vector2 p) => (p - Centre).sqrMagnitude < Radius * Radius;

        bool PassesNear(List<Vector2> path)
        {
            for (int i = 1; i < path.Count; i++)
                if (DistanceToSegment(Centre, path[i - 1], path[i]) < Radius) return true;
            return false;
        }

        void FindApproaches(GeoConverter geo, LightState[] lights)
        {
            var found = new Dictionary<Street, Approach>();
            for (int i = 0; i < lights.Length; i++)
            {
                Vector3 world = geo.ToWorld(lights[i].Lon, lights[i].Lat);
                var light = new Vector2(world.x, world.z);
                if (!IsNear(light)) continue;
                Street best = null;
                float bestDistance = float.MaxValue;
                foreach (Street street in Streets)
                {
                    float distance = (street.End - light).magnitude;
                    if (distance >= bestDistance || distance > street.Width / 2 + 2) continue;
                    best = street;
                    bestDistance = distance;
                }
                if (best == null) continue;
                // the avenue may end with a tiny road: the lights belong to the last one
                Street last = Streets.Find(s => s != best && s.Length < ShortRoad && (s.Start - best.End).magnitude < 1
                                                && (s.End - light).magnitude < s.Width / 2 + 2);
                if (last != null) best = last;
                if (!found.TryGetValue(best, out Approach approach))
                {
                    approach = new Approach { Street = best, Direction = DirectionAtEnd(best) };
                    found.Add(best, approach);
                    Approaches.Add(approach);
                }
                approach.Heads.Add((i, Vector2.Dot(light - best.End, approach.Right)));
            }
        }

        /// <summary>Coordinates are rounded to 10 cm: a tiny road takes the direction of the road before it.</summary>
        Vector2 DirectionAtEnd(Street street)
        {
            if (street.Length < ShortRoad)
                foreach (Street before in Streets)
                    if (before.Length >= ShortRoad && (before.End - street.Start).magnitude < ShortRoad) return DirectionAtEnd(before);
            return (street.End - PointAt(street.Path, street.Length - ShortRoad, out _)).normalized;
        }

        Vector2 DirectionAtStart(Street street)
        {
            if (street.Length < ShortRoad)
                foreach (Street after in Streets)
                    if (after.Length >= ShortRoad && (after.Start - street.End).magnitude < ShortRoad) return DirectionAtStart(after);
            return (PointAt(street.Path, ShortRoad, out _) - street.Start).normalized;
        }

        void FindCrossings()
        {
            Approaches.Sort((a, b) => (a.Street.End - Centre).sqrMagnitude.CompareTo((b.Street.End - Centre).sqrMagnitude));
            const float gap = 2.4f;                 // from the stop line to the middle of the crossing
            foreach (Approach approach in Approaches)
            {
                Vector2 centre = approach.Street.End + approach.Direction * gap;
                if (!AddCrossing(centre, approach.Direction, approach.Street.Width)) continue;
                // the opposite direction of the same avenue leaves next to it, on the left
                Street opposite = null;
                float bestDistance = 30;
                foreach (Street street in Streets)
                {
                    Vector2 toStart = street.Start - approach.Street.End;
                    if (Mathf.Abs(Vector2.Dot(toStart, approach.Direction)) > 14 || Vector2.Dot(toStart, approach.Right) > 0) continue;
                    if (toStart.magnitude >= bestDistance || Vector2.Dot(DirectionAtStart(street), approach.Direction) > -0.7f) continue;
                    opposite = street;
                    bestDistance = toStart.magnitude;
                }
                if (opposite == null) continue;
                Vector2 direction = DirectionAtStart(opposite);
                AddCrossing(opposite.Start - direction * gap, direction, opposite.Width);
            }
        }

        bool AddCrossing(Vector2 centre, Vector2 direction, float width)
        {
            foreach (Crossing other in Crossings)
                if ((other.Centre - centre).magnitude < 24 && Mathf.Abs(Vector2.Dot(other.Direction, direction)) > 0.7f
                    && Mathf.Abs(Vector2.Dot(other.Centre - centre, new Vector2(-direction.y, direction.x))) < 3) return false;
            Crossings.Add(new Crossing { Centre = centre, Direction = direction, Width = width });
            return true;
        }

        void PlaceLampsAndTrees()
        {
            foreach (Street street in Streets)
                for (float s = 12; s < street.Length - 6; s += 30)
                {
                    Vector2 onRoad = PointAt(street.Path, s, out Vector2 direction), right = new Vector2(direction.y, -direction.x);
                    Vector2 lamp = onRoad + right * (street.Width / 2 + 0.9f);
                    if (IsFree(lamp, 0.4f) && !Lamps.Exists(l => (l.position - lamp).magnitude < 14)) Lamps.Add((lamp, -right));
                }
            foreach (Street street in Streets)
                for (float s = 5; s < street.Length - 5; s += 11)
                {
                    Vector2 onRoad = PointAt(street.Path, s, out Vector2 direction), right = new Vector2(direction.y, -direction.x);
                    TryAddTree(onRoad + right * (street.Width / 2 + 1.6f));
                    TryAddTree(onRoad - right * (street.Width / 2 + 3));         // the middle of the avenue, when it has one
                }
        }

        void TryAddTree(Vector2 tree)
        {
            if (!IsFree(tree, 1.2f) || Trees.Exists(t => (t - tree).magnitude < 8) || Lamps.Exists(l => (l.position - tree).magnitude < 4)) return;
            foreach (Approach approach in Approaches)           // keep the traffic lights visible
                if ((approach.Street.End - tree).magnitude < approach.Street.Width / 2 + 9) return;
            Trees.Add(tree);
        }

        /// <summary>True when nothing is built there: no road, junction nor building closer than margin.</summary>
        public bool IsFree(Vector2 point, float margin)
        {
            if (!IsNear(point)) return false;
            foreach (Street street in Streets)
                for (int i = 1; i < street.Path.Count; i++)
                    if (DistanceToSegment(point, street.Path[i - 1], street.Path[i]) < street.Width / 2 + margin) return false;
            return !Junctions.Exists(j => IsInside(point, j, margin)) && !buildings.Exists(b => IsInside(point, b, margin));
        }

        static bool IsInside(Vector2 point, List<Vector2> outline, float margin)
        {
            bool inside = false;
            for (int i = 0, j = outline.Count - 1; i < outline.Count; j = i++)
            {
                if (DistanceToSegment(point, outline[j], outline[i]) < margin) return true;
                if (outline[i].y > point.y != outline[j].y > point.y
                    && point.x < (outline[j].x - outline[i].x) * (point.y - outline[i].y) / (outline[j].y - outline[i].y) + outline[i].x) inside = !inside;
            }
            return inside;
        }

        static float DistanceToSegment(Vector2 p, Vector2 a, Vector2 b)
        {
            Vector2 d = b - a;
            float t = d.sqrMagnitude < 1e-6f ? 0 : Mathf.Clamp01(Vector2.Dot(p - a, d) / d.sqrMagnitude);
            return (a + d * t - p).magnitude;
        }

        static float LengthOf(List<Vector2> path)
        {
            float length = 0;
            for (int i = 1; i < path.Count; i++) length += (path[i] - path[i - 1]).magnitude;
            return length;
        }

        public static Vector2 PointAt(List<Vector2> path, float distance, out Vector2 direction)
        {
            for (int i = 1; ; i++)
            {
                Vector2 step = path[i] - path[i - 1];
                direction = step.normalized;
                if (distance <= step.magnitude || i == path.Count - 1)
                    return path[i - 1] + direction * Mathf.Clamp(distance, 0, step.magnitude);
                distance -= step.magnitude;
            }
        }

        /// <summary>The parts of a line, shifted to its left, that lie inside the detailed area.</summary>
        public List<List<Vector2>> NearParts(Street street, float left)
        {
            var parts = new List<List<Vector2>>();
            List<Vector2> current = null;
            int steps = Mathf.Max(1, Mathf.CeilToInt(street.Length / 3));
            for (int i = 0; i <= steps; i++)
            {
                Vector2 point = PointAt(street.Path, street.Length * i / steps, out Vector2 direction);
                if (!IsNear(point)) { current = null; continue; }
                if (current == null) parts.Add(current = new List<Vector2>());
                current.Add(point + new Vector2(-direction.y, direction.x) * left);
            }
            parts.RemoveAll(p => p.Count < 2);
            return parts;
        }
    }
}
