using System.Collections.Generic;
using UnityEngine;

namespace Traffic
{
    /// <summary>Builds the static city as a few large meshes: far cheaper to draw than thousands of objects.</summary>
    public static class CityMeshes
    {
        public const float LaneWidth = 3.2f;
        const float Overlap = 0.4f;                                 // hides the thin gaps between neighbouring roads
        const float JunctionHeight = 0.17f, RoadHeight = 0.2f, HighlightHeight = 0.3f;       // slightly apart, to avoid flickering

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

        public static Mesh Buildings(IEnumerable<Building> buildings, GeoConverter geo)
        {
            var mesh = new MeshData();
            foreach (Building building in buildings)
            {
                if (!TryGetOutline(building.Footprint, geo, out List<Vector2> outline)) continue;
                mesh.AddFlatPolygon(outline, building.Height);
                mesh.AddWalls(outline, building.Height);
            }
            return mesh.ToMesh("Buildings");
        }

        /// <summary>Counter-clockwise outline; false when the shape has no surface.</summary>
        public static bool TryGetOutline(double[][] points, GeoConverter geo, out List<Vector2> outline)
        {
            outline = geo.ToGround(points, closed: true);
            if (outline.Count < 3) return false;
            float area = Triangulator.SignedArea(outline);
            if (area < 0) outline.Reverse();
            return Mathf.Abs(area) > 0.5f;
        }
    }
}
