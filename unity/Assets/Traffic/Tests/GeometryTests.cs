using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;

namespace Traffic.Tests
{
    public class GeometryTests
    {
        const double Lon = -7.633, Lat = 33.587;

        [Test]
        public void EastIsXAndNorthIsZ()
        {
            var geo = new GeoConverter(Lon, Lat);
            Assert.AreEqual(Vector3.zero, geo.ToWorld(Lon, Lat));
            Vector3 p = geo.ToWorld(Lon + 0.01, Lat + 0.01);
            // reference values at this latitude, from the UTM projection used by SUMO
            Assert.AreEqual(928.4f, p.x, 1);
            Assert.AreEqual(1109.2f, p.z, 1);
        }

        [TestCase(0, 0, -1)]        // facing north: the centre is south of the front bumper
        [TestCase(90, -1, 0)]       // facing east: the centre is west of it
        [TestCase(180, 0, 1)]
        [TestCase(270, 1, 0)]
        public void VehicleCentreIsBehindItsFrontBumper(float angle, float x, float z)
        {
            VehicleView.Pose(Vector3.zero, angle, new Vector3(2, 2, 2), out Vector3 centre, out _);
            Assert.AreEqual(x, centre.x, 1e-4f);
            Assert.AreEqual(z, centre.z, 1e-4f);
        }

        [Test]
        public void TriangulatesAConcaveShape()
        {
            // L shape of area 3
            var shape = new List<Vector2> { new(0, 0), new(2, 0), new(2, 1), new(1, 1), new(1, 2), new(0, 2) };
            List<int> triangles = Triangulator.Triangulate(shape);
            Assert.AreEqual(12, triangles.Count);
            float area = 0;
            for (int i = 0; i < triangles.Count; i += 3)
            {
                float part = Triangulator.SignedArea(new[] { shape[triangles[i]], shape[triangles[i + 1]], shape[triangles[i + 2]] });
                Assert.Greater(part, 0);
                area += part;
            }
            Assert.AreEqual(3, area, 1e-5f);
        }

        [Test]
        public void MeshesFaceOutwards()
        {
            double d = 0.0005;
            // clockwise on purpose: OpenStreetMap does not guarantee any direction
            var square = new[] { new[] { Lon, Lat }, new[] { Lon, Lat + d }, new[] { Lon + d, Lat + d }, new[] { Lon + d, Lat }, new[] { Lon, Lat } };
            var map = new CityMap
            {
                Roads = new[] { new Road { Lanes = 2, Path = new[] { new[] { Lon, Lat }, new[] { Lon + d, Lat }, new[] { Lon + d, Lat + d } } } },
                Junctions = new[] { square, new[] { new[] { Lon, Lat }, new[] { Lon + d, Lat }, new[] { Lon, Lat } } },
                Buildings = new[] { new Building { Footprint = square, Height = 9 } },
            };
            var geo = new GeoConverter(Lon, Lat);
            foreach (Mesh mesh in new[] { CityMeshes.Roads(map, geo), CityMeshes.Junctions(map, geo), CityMeshes.Buildings(map.Buildings, geo) })
            {
                Vector3[] v = mesh.vertices, n = mesh.normals;
                int[] t = mesh.triangles;
                Assert.Greater(t.Length, 0);
                for (int i = 0; i < t.Length; i += 3)
                {
                    Vector3 visibleSide = Vector3.Cross(v[t[i + 1]] - v[t[i]], v[t[i + 2]] - v[t[i]]).normalized;
                    Assert.Greater(Vector3.Dot(visibleSide, n[t[i]]), 0.99f, mesh.name);
                }
                Object.DestroyImmediate(mesh);
            }
        }
    }
}
