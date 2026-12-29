using System.Collections.Generic;
using UnityEngine;

namespace Traffic
{
    /// <summary>Reuses cubes instead of creating and destroying them all the time.</summary>
    public class ObjectPool
    {
        readonly Transform parent;
        readonly string name;
        readonly Mesh cube;
        readonly Stack<MeshRenderer> free = new Stack<MeshRenderer>();

        public int CreatedCount { get; private set; }

        public ObjectPool(Transform parent, string name, Mesh cube)
        {
            this.parent = parent;
            this.name = name;
            this.cube = cube;
        }

        public MeshRenderer Take()
        {
            if (free.Count > 0)
            {
                MeshRenderer reused = free.Pop();
                reused.gameObject.SetActive(true);
                return reused;
            }
            CreatedCount++;
            // no collider nor rigidbody: SUMO alone decides where things are
            var item = new GameObject(name, typeof(MeshFilter), typeof(MeshRenderer)) { layer = DayNight.MovingLayer };
            item.transform.SetParent(parent, false);
            item.GetComponent<MeshFilter>().sharedMesh = cube;
            return item.GetComponent<MeshRenderer>();
        }

        public void Release(MeshRenderer item)
        {
            item.gameObject.SetActive(false);
            free.Push(item);
        }
    }
}
