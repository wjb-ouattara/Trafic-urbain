using System.Collections.Generic;
using UnityEngine;

namespace Traffic
{
    /// <summary>Finds the road under a point of the ground, by calculation only: no colliders.</summary>
    public class RoadPicker
    {
        // the server never puts an accident on a road this short: do not offer it
        const float MinLength = 16;

        class Candidate
        {
            public Road Road;
            public List<Vector2> Path;
            public float HalfWidth;
        }

        readonly List<Candidate> candidates = new List<Candidate>();

        public RoadPicker(CityMap map, GeoConverter geo)
        {
            foreach (Road road in map.Roads)
            {
                List<Vector2> path = geo.ToGround(road.Path, closed: false);
                float length = 0;
                for (int i = 1; i < path.Count; i++) length += (path[i] - path[i - 1]).magnitude;
                if (length > MinLength)
                    candidates.Add(new Candidate { Road = road, Path = path, HalfWidth = road.Lanes * CityMeshes.LaneWidth / 2 });
            }
        }

        /// <summary>
        /// The road at this point, or at most tolerance metres away from its edge; null if there is none.
        /// axisPoint is the closest point in the middle of that road. Each direction of a street is a separate
        /// road, so sending axisPoint to the server designates the right direction.
        /// </summary>
        public Road Find(Vector2 ground, float tolerance, out Vector2 axisPoint)
        {
            Road best = null;
            float bestGap = tolerance;
            axisPoint = ground;
            foreach (Candidate candidate in candidates)
                for (int i = 1; i < candidate.Path.Count; i++)
                {
                    Vector2 a = candidate.Path[i - 1], d = candidate.Path[i] - a;
                    Vector2 closest = a + d * Mathf.Clamp01(Vector2.Dot(ground - a, d) / d.sqrMagnitude);
                    float gap = (ground - closest).magnitude - candidate.HalfWidth;      // negative on the road
                    if (gap >= bestGap) continue;
                    bestGap = gap;
                    best = candidate.Road;
                    axisPoint = closest;
                }
            return best;
        }
    }
}
