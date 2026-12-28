using System;
using NUnit.Framework;
using UnityEngine;

namespace Traffic.Tests
{
    public class StreetPlanTests
    {
        readonly GeoConverter geo = new GeoConverter(-7.63, 33.585);

        double[] Point(float x, float z)
        {
            geo.ToLonLat(new Vector3(x, 0, z), out double lon, out double lat);
            return new[] { lon, lat };
        }

        Road Street(string id, params (float x, float z)[] points) =>
            new Road { Id = id, Lanes = 2, Path = Array.ConvertAll(points, p => Point(p.x, p.z)) };

        LightState Light(float x, float z)
        {
            double[] p = Point(x, z);
            return new LightState { Lon = p[0], Lat = p[1], State = 'r' };
        }

        // an avenue arriving from the west, ending with a tiny road, and the opposite direction 14 m further north
        StreetPlan Plan(params LightState[] lights) => new StreetPlan(new CityMap
        {
            Roads = new[] { Street("in", (-100, -7), (-10, -7)), Street("tiny", (-10, -7), (-9.8f, -6.9f)), Street("out", (-10, 7), (-100, 7)) },
            Junctions = new[] { new[] { Point(-9.8f, -10.2f), Point(-9.8f, 10.2f), Point(10, 10), Point(10, -10) } },
            Buildings = new[] { new Building { Footprint = new[] { Point(-60, -30), Point(-60, -10.5f), Point(-40, -10.5f), Point(-40, -30) }, Height = 9 } },
        }, geo, Vector2.zero, lights);

        [Test]
        public void MastsFollowTheTrafficLights()
        {
            StreetPlan plan = Plan(Light(-9.8f, -8.5f), Light(-9.8f, -5.3f), Light(500, 500));
            Assert.AreEqual(1, plan.Approaches.Count);
            StreetPlan.Approach approach = plan.Approaches[0];
            Assert.AreEqual("tiny", approach.Street.Road.Id);
            Assert.Greater(approach.Direction.x, 0.99f);        // the direction of the avenue, not of the tiny road
            Assert.AreEqual(2, approach.Heads.Count);
            Assert.AreEqual(1.6f, approach.Heads[0].offset, 0.2f);      // southern lane: on the right when going east
            Assert.AreEqual(-1.6f, approach.Heads[1].offset, 0.2f);
        }

        [Test]
        public void ThereIsACrossingOnBothDirections()
        {
            StreetPlan plan = Plan(Light(-9.8f, -7));
            Assert.AreEqual(2, plan.Crossings.Count);
            Assert.AreEqual(7, plan.Crossings[1].Centre.y, 0.1f);
        }

        [Test]
        public void NothingStandsOnTheRoadsNorInTheBuildings()
        {
            StreetPlan plan = Plan(Light(-9.8f, -7));
            Assert.IsNotEmpty(plan.Lamps);
            Assert.IsNotEmpty(plan.Trees);
            foreach ((Vector2 lamp, Vector2 _) in plan.Lamps) Assert.IsTrue(plan.IsFree(lamp, 0.3f));
            foreach (Vector2 tree in plan.Trees)
            {
                Assert.Greater(Mathf.Abs(Mathf.Abs(tree.y) - 7), 3.2f);
                Assert.IsFalse(tree.x > -60 && tree.x < -40 && tree.y < -10.5f);
            }
            Assert.IsFalse(plan.IsFree(new Vector2(-50, -20), 0));      // inside the building
            Assert.IsFalse(plan.IsFree(new Vector2(0, 0), 0));          // inside the junction
        }

        [Test]
        public void BoxesAndCylindersFaceOutwards()
        {
            foreach (bool box in new[] { true, false })
            {
                var data = new MeshData();
                if (box) data.AddBox(Vector3.zero, new Vector3(1, 2, 3), Quaternion.Euler(10, 20, 30));
                else data.AddCylinder(Vector3.down, Vector3.up, 1, 0.5f, 8);
                Mesh mesh = data.ToMesh("Shape");
                Vector3[] v = mesh.vertices;
                int[] t = mesh.triangles;
                for (int i = 0; i < t.Length; i += 3)
                {
                    Vector3 a = v[t[i]], b = v[t[i + 1]], c = v[t[i + 2]];
                    Assert.Greater(Vector3.Dot(Vector3.Cross(b - a, c - a), a + b + c), 0);
                }
                UnityEngine.Object.DestroyImmediate(mesh);
            }
        }

        [TestCase(0, -62)]
        [TestCase(6.5, 0)]
        [TestCase(12.75, 62)]
        [TestCase(19, 0)]
        [TestCase(36.75, 62)]       // the next day
        public void TheSunFollowsTheClock(double hour, float height) =>
            Assert.AreEqual(height, DayNight.SunHeight(hour * 3600), 2.5f);

        [Test]
        public void AVehicleKeepsItsModel()
        {
            int number = VehicleModels.NumberOf("trip42");
            Assert.AreEqual(number, VehicleModels.NumberOf("trip42"));
            Assert.GreaterOrEqual(number, 0);
        }
    }
}
