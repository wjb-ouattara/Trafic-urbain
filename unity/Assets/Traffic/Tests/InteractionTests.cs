using Newtonsoft.Json;
using NUnit.Framework;
using UnityEngine;

namespace Traffic.Tests
{
    public class InteractionTests
    {
        const double Lon = -7.633, Lat = 33.587;
        readonly GeoConverter geo = new GeoConverter(Lon, Lat);

        double[] Point(float x, float z)
        {
            geo.ToLonLat(new Vector3(x, 0, z), out double lon, out double lat);
            return new[] { lon, lat };
        }

        Road Street(string id, int lanes, params (float x, float z)[] points) =>
            new Road { Id = id, Lanes = lanes, Path = System.Array.ConvertAll(points, p => Point(p.x, p.z)) };

        [Test]
        public void ConvertsBackToLongitudeAndLatitude()
        {
            geo.ToLonLat(geo.ToWorld(Lon + 0.004, Lat - 0.003), out double lon, out double lat);
            Assert.AreEqual(Lon + 0.004, lon, 1e-8);
            Assert.AreEqual(Lat - 0.003, lat, 1e-8);
        }

        [Test]
        public void PicksTheRightDirectionOfAStreet()
        {
            // two opposite directions, 6.4 m wide each, side by side
            var map = new CityMap { Roads = new[] { Street("east", 2, (-50, -3.2f), (50, -3.2f)), Street("west", 2, (50, 3.2f), (-50, 3.2f)) } };
            var picker = new RoadPicker(map, geo);
            Assert.AreEqual("east", picker.Find(new Vector2(10, -0.5f), 0, out Vector2 axis).Id);
            Assert.AreEqual(10, axis.x, 0.01f);
            Assert.AreEqual(-3.2f, axis.y, 0.01f);
            Assert.AreEqual("west", picker.Find(new Vector2(10, 0.5f), 0, out _).Id);
        }

        [Test]
        public void IgnoresFarAndVeryShortRoads()
        {
            var map = new CityMap { Roads = new[] { Street("long", 1, (0, 0), (100, 0)), Street("short", 1, (0, 50), (10, 50)) } };
            var picker = new RoadPicker(map, geo);
            Assert.IsNull(picker.Find(new Vector2(50, 10), 5, out _));
            Assert.AreEqual("long", picker.Find(new Vector2(50, 5), 5, out _).Id);
            Assert.IsNull(picker.Find(new Vector2(5, 50), 5, out _));       // the server refuses accidents there
        }

        [Test]
        public void PicksARotatedCube()
        {
            var cube = new GameObject("Cube").transform;
            cube.SetPositionAndRotation(new Vector3(0, 0, 0), Quaternion.Euler(0, 90, 0));
            cube.localScale = new Vector3(2, 1.5f, 5);      // turned: 5 m along X, 2 m along Z
            Ray Down(float x, float z) => new Ray(new Vector3(x, 100, z), Vector3.down);
            Assert.AreEqual(99.25f, CubePicker.Distance(Down(2.4f, 0), cube, 0).Value, 0.01f);
            Assert.IsNull(CubePicker.Distance(Down(0, 1.5f), cube, 0));
            Assert.IsNotNull(CubePicker.Distance(Down(0, 1.5f), cube, 1));
            Assert.IsNull(CubePicker.Distance(new Ray(new Vector3(0, 100, 0), Vector3.up), cube, 0));
            Object.DestroyImmediate(cube.gameObject);
        }

        [Test]
        public void CommandsUseTheServerFormat()
        {
            Assert.AreEqual(@"{""action"":""create_accident"",""lon"":-7.5,""lat"":33.5,""all_lanes"":true}",
                            JsonConvert.SerializeObject(Commands.CreateAccident(-7.5, 33.5, true)));
            Assert.AreEqual(@"{""action"":""set_sensor_failure"",""road"":""12#0"",""failed"":false}",
                            JsonConvert.SerializeObject(Commands.SetSensorFailure("12#0", false)));
            Assert.AreEqual(@"{""action"":""clear_accidents""}", JsonConvert.SerializeObject(Commands.ClearAccidents()));
            Assert.AreEqual(@"{""action"":""restart"",""scenario"":""demo_accident""}", JsonConvert.SerializeObject(Commands.Restart("demo_accident")));
            Assert.AreEqual(@"{""action"":""set_paused"",""paused"":true}", JsonConvert.SerializeObject(Commands.SetPaused(true)));
            Assert.AreEqual(@"{""action"":""set_speed"",""value"":10}", JsonConvert.SerializeObject(Commands.SetSpeed(10)));
        }

        [TestCase("Boulevard Moulay Youssef شارع مولاي يوسف", "Boulevard Moulay Youssef")]
        [TestCase("Accident demandé : Rue A زنقة", "Accident demandé : Rue A")]
        [TestCase("زنقة", "زنقة")]
        [TestCase("", "Rue sans nom")]
        public void ShortensStreetNames(string name, string expected)
        {
            Assert.AreEqual(expected, StatusPanel.ShortName(name));
        }

        [Test]
        public void ZoomKeepsThePointUnderTheMouse()
        {
            var direction = new Vector3(0, -1, 1).normalized;
            Vector3 target = new Vector3(20, 0, 10), point = CityCamera.GroundPoint(new Ray(target - direction * 100, new Vector3(0.3f, -1, 0.9f)), 1000);
            Vector3 before = point - (target - direction * 100);
            Vector3 after = point - (CityCamera.ZoomTarget(target, point, 0.5f) - direction * 50);
            Assert.AreEqual(0, point.y, 1e-3f);
            Assert.AreEqual(0, Vector3.Angle(before, after), 0.05f);
        }

        [Test]
        public void GroundPointStopsNearTheHorizon()
        {
            Vector3 point = CityCamera.GroundPoint(new Ray(new Vector3(0, 50, 0), new Vector3(0, 0.1f, 1)), 400);
            Assert.AreEqual(0, point.y);
            Assert.Less(point.z, 401);
        }

        [Test]
        public void ChosenLightDoesNotDependOnTheSimulation()
        {
            const double night = 1.75 * 3600;
            Assert.Greater(DayNight.SunHeight(DayNight.LightClock(DayNight.Lighting.Day, night)), 45);
            Assert.That(DayNight.SunHeight(DayNight.LightClock(DayNight.Lighting.Evening, night)), Is.InRange(3, 15));
            Assert.Less(DayNight.SunHeight(DayNight.LightClock(DayNight.Lighting.Night, 12 * 3600)), 0);
            Assert.AreEqual(night, DayNight.LightClock(DayNight.Lighting.Clock, night));
        }

        [Test]
        public void SensorsShowTheirFailure()
        {
            var root = new GameObject("Test");
            var view = new SensorView(root.transform, null, new TrafficMaterials());
            view.Build(new CityMap { Sensors = new[] { new Sensor { Road = "a", Position = Point(0, 0) }, new Sensor { Road = "b", Position = Point(50, 0) } } }, geo);
            view.SetScale(1);
            view.Show(new[] { "b" });
            Assert.IsFalse(view.HasFailed("a"));
            Assert.IsTrue(view.HasFailed("b"));
            Assert.AreEqual("b", view.Pick(new Ray(new Vector3(50, 100, 0), Vector3.down), 0));
            Assert.IsNull(view.Pick(new Ray(new Vector3(25, 100, 0), Vector3.down), 0));
            Object.DestroyImmediate(root);
        }
    }
}
