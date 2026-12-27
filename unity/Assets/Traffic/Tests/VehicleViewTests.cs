using NUnit.Framework;
using UnityEngine;

namespace Traffic.Tests
{
    public class VehicleViewTests
    {
        GameObject root;
        VehicleView view;
        readonly GeoConverter geo = new GeoConverter(0, 0);

        [SetUp]
        public void SetUp()
        {
            root = new GameObject("Test");
            view = new VehicleView(root.transform, null, new TrafficMaterials());
        }

        [TearDown]
        public void TearDown() => Object.DestroyImmediate(root);

        static VehicleState Car(string id, double lat = 0, float angle = 0, string type = "car") =>
            new VehicleState { Id = id, Lat = lat, Angle = angle, Type = type };

        [Test]
        public void CubesAreReused()
        {
            view.Show(new[] { Car("a"), Car("b") }, geo, 1);
            view.Show(new[] { Car("b"), Car("c") }, geo, 1);
            view.Show(new[] { Car("d"), Car("e") }, geo, 1);
            Assert.AreEqual(2, view.Count);
            Assert.LessOrEqual(view.CreatedCount, 4);
            int created = view.CreatedCount;
            for (int i = 0; i < 50; i++) view.Show(new[] { Car("x" + i), Car("y" + i) }, geo, 1);
            Assert.AreEqual(created, view.CreatedCount);
        }

        [Test]
        public void MovesSmoothlyAndTurnsTheShortWay()
        {
            view.Show(new[] { Car("a", 0, 350) }, geo, 1);
            view.Show(new[] { Car("a", 0.0001, 10) }, geo, 1);         // 11 m further north
            view.Move(0.5f);
            Transform cube = root.transform.GetChild(0);
            Assert.AreEqual(0, Mathf.DeltaAngle(0, cube.eulerAngles.y), 0.1f);
            Assert.AreEqual(5.53f - 2.3f, cube.position.z, 0.05f);
        }

        [Test]
        public void JumpsWhenSumoMovesAVehicleFarAway()
        {
            view.Show(new[] { Car("a") }, geo, 1);
            view.Show(new[] { Car("a", 0.01) }, geo, 1);
            view.Move(0);
            Assert.Greater(root.transform.GetChild(0).position.z, 1000);
        }

        [Test]
        public void ACrashedTruckKeepsItsSize()
        {
            view.Show(new[] { Car("a", type: "truck") }, geo, 1);
            view.Show(new[] { Car("a", type: "accident") }, geo, 1);
            view.Move(1);
            Assert.AreEqual(VehicleView.SizeOf("truck"), root.transform.GetChild(0).localScale);
        }
    }
}
