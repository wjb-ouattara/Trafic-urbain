using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;

namespace Traffic.Tests
{
    public class TwinCenterTests
    {
        static List<Vector2> Block(float x, float z, float width, float depth) => new List<Vector2> { new(x, z), new(x + width, z), new(x + width, z + depth), new(x, z + depth) };

        [Test]
        public void TowersKeepTheHeightOfTheMapAndOneBaseHasTheSign()
        {
            var buildings = new List<(List<Vector2>, float)> { (Block(0, 30, 28, 28), 115), (Block(50, 30, 28, 28), 115), (Block(0, 0, 40, 20), 12), (Block(40, 0, 40, 20), 12) };
            var twin = new TwinCenter(buildings, (from, to) => from.x == 40 && to.x == 40, new Vector2(100, -50));
            Assert.AreEqual(115, twin.Walls.bounds.max.y, 0.01f);
            Assert.GreaterOrEqual(twin.Walls.bounds.min.y, 0);
            Assert.GreaterOrEqual(twin.Walls.bounds.min.x, -1);     // only narrow ledges go over the pavement
            Assert.LessOrEqual(twin.Walls.bounds.max.x, 81);
            Assert.AreEqual(6, twin.Panes.GetIndexCount(2));        // one sign, two triangles
        }
    }
}
