using System;
using System.Collections.Generic;
using UnityEngine;

namespace Traffic
{
    /// <summary>
    /// Longitude and latitude to metres: X = east, Y = up, Z = north, origin at the city centre.
    /// The Earth is treated as flat, which is accurate to a few decimetres over a district.
    /// </summary>
    public class GeoConverter
    {
        readonly double centreLon, centreLat, metresPerLon, metresPerLat;

        /// <summary>East-west and north-south size of the city, in metres.</summary>
        public Vector2 Size { get; private set; }

        public GeoConverter(double centreLon, double centreLat)
        {
            this.centreLon = centreLon;
            this.centreLat = centreLat;
            // radii of curvature of the WGS84 ellipsoid
            const double a = 6378137, e2 = 0.00669437999014;
            double latitude = centreLat * Math.PI / 180, s = Math.Sin(latitude), w = Math.Sqrt(1 - e2 * s * s);
            metresPerLon = a / w * Math.Cos(latitude) * Math.PI / 180;
            metresPerLat = a * (1 - e2) / (w * w * w) * Math.PI / 180;
        }

        public static GeoConverter ForCity(CityMap map)
        {
            double west = double.MaxValue, east = double.MinValue, south = double.MaxValue, north = double.MinValue;
            foreach (Road road in map.Roads)
                foreach (double[] p in road.Path)
                {
                    west = Math.Min(west, p[0]); east = Math.Max(east, p[0]);
                    south = Math.Min(south, p[1]); north = Math.Max(north, p[1]);
                }
            var geo = new GeoConverter((west + east) / 2, (south + north) / 2);
            geo.Size = new Vector2((float)((east - west) * geo.metresPerLon), (float)((north - south) * geo.metresPerLat));
            return geo;
        }

        public Vector3 ToWorld(double lon, double lat, float height = 0)
        {
            return new Vector3((float)((lon - centreLon) * metresPerLon), height, (float)((lat - centreLat) * metresPerLat));
        }

        public void ToLonLat(Vector3 world, out double lon, out double lat)
        {
            lon = centreLon + world.x / metresPerLon;
            lat = centreLat + world.z / metresPerLat;
        }

        /// <summary>Points on the ground (x = east, y = north), without repeated points nor the closing point.</summary>
        public List<Vector2> ToGround(double[][] points, bool closed)
        {
            var result = new List<Vector2>(points.Length);
            foreach (double[] p in points)
            {
                Vector3 world = ToWorld(p[0], p[1]);
                var point = new Vector2(world.x, world.z);
                if (result.Count == 0 || (result[result.Count - 1] - point).sqrMagnitude > 1e-4f) result.Add(point);
            }
            if (closed && result.Count > 1 && (result[0] - result[result.Count - 1]).sqrMagnitude <= 1e-4f)
                result.RemoveAt(result.Count - 1);
            return result;
        }
    }
}
