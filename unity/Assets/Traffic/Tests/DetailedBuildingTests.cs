using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;

namespace Traffic.Tests
{
    public class DetailedBuildingTests
    {
        const float Height = 24;
        static readonly List<Vector2> Footprint = new List<Vector2> { new(0, 0), new(24, 0), new(24, 14), new(10, 14), new(10, 22), new(0, 22) };

        static DetailedBuilding Build(int seed) =>
            new DetailedBuilding(Footprint, Height, (middle, outwards) => outwards.y < -0.5f, new Vector2(12, -20), seed);

        [Test]
        public void StaysOnTheFootprintOfTheMap()
        {
            Mesh mesh = Build(1).Mesh;
            Assert.AreEqual(12, mesh.subMeshCount);        // one per material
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

        [Test]
        public void OffsetMovesEveryWallByTheDistance()
        {
            List<Vector2> larger = DetailedBuilding.Offset(new List<Vector2> { new(0, 0), new(4, 0), new(4, 4), new(0, 4) }, 1);
            Assert.AreEqual(new Vector2(-1, -1), larger[0]);
            Assert.AreEqual(new Vector2(5, 5), larger[2]);
        }
    }
}
