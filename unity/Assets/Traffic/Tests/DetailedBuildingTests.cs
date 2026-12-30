using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;

namespace Traffic.Tests
{
    public class DetailedBuildingTests
    {
        const float Height = 24;
        static readonly List<Vector2> Footprint = new List<Vector2> { new(0, 0), new(24, 0), new(24, 14), new(10, 14), new(10, 22), new(0, 22) };

        static DetailedBuilding Build(int seed, float height = Height, bool simple = false, WallSide back = WallSide.Back) =>
            new DetailedBuilding(Footprint, height, seed == 1 ? BuildingStyle.Corner : BuildingStyle.Draw(seed, height),
                (from, to) => from.y == 0 && to.y == 0 ? WallSide.Street : back, new Vector2(12, -20), seed, simple);

        static int Triangles(Mesh mesh)
        {
            int count = 0;
            for (int i = 0; i < mesh.subMeshCount; i++) count += (int)mesh.GetIndexCount(i) / 3;
            return count;
        }

        [Test]
        public void StaysOnTheFootprintOfTheMap()
        {
            Mesh mesh = Build(1).Mesh;
            Bounds bounds = mesh.bounds;
            // balconies and awnings go over the pavement, never over the road
            Assert.GreaterOrEqual(bounds.min.x, -1.4f);
            Assert.GreaterOrEqual(bounds.min.z, -1.4f);
            Assert.LessOrEqual(bounds.max.x, 25.4f);
            Assert.LessOrEqual(bounds.max.z, 23.4f);
            Assert.GreaterOrEqual(bounds.min.y, 0);
            Assert.GreaterOrEqual(bounds.max.y, Height);
            Assert.Less(bounds.max.y, Height + 6);         // sign on the roof
        }

        [Test]
        public void SameSeedGivesTheSameBuilding()
        {
            CollectionAssert.AreEqual(Build(3).Mesh.vertices, Build(3).Mesh.vertices);
            Assert.IsNotEmpty(Build(3).ShopLights);
        }

        [TestCase(3)]           // a hut, a small house, a block of flats, a tower: the heights of the map
        [TestCase(9)]
        [TestCase(18)]
        [TestCase(51)]
        public void EveryHeightHasALightVersionOfTheSameSize(float height)
        {
            for (int seed = 2; seed < 12; seed++)
            {
                DetailedBuilding full = Build(seed, height), light = Build(seed, height, simple: true);
                Assert.Less(Triangles(light.Mesh), Mathf.Max(200, Triangles(full.Mesh) * 0.6f));
                Assert.AreEqual(Triangles(full.Panes), Triangles(light.Panes));         // the same rooms are lit at night
                Assert.AreEqual(full.Mesh.bounds.max.y, light.Mesh.bounds.max.y, 0.01f);
                Assert.AreEqual(height, Build(seed, height).Mesh.bounds.max.y, 4);
            }
        }

        [Test]
        public void NoWindowOnAWallHiddenByANeighbour() =>
            Assert.Less(Triangles(Build(4, back: WallSide.Blind).Panes), Triangles(Build(4).Panes));

        [Test]
        public void OffsetMovesEveryWallByTheDistance()
        {
            List<Vector2> larger = DetailedBuilding.Offset(new List<Vector2> { new(0, 0), new(4, 0), new(4, 4), new(0, 4) }, 1);
            Assert.AreEqual(new Vector2(-1, -1), larger[0]);
            Assert.AreEqual(new Vector2(5, 5), larger[2]);
        }
    }
}
