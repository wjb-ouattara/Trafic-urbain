using UnityEngine;

namespace Traffic
{
    /// <summary>Tells whether the mouse points at a cube, whatever its rotation. No collider needed.</summary>
    public static class CubePicker
    {
        /// <summary>
        /// Distance along the ray, or null when the cube is missed.
        /// margin, in metres, makes small cubes easier to click.
        /// </summary>
        public static float? Distance(Ray ray, Transform cube, float margin)
        {
            Matrix4x4 toCube = cube.worldToLocalMatrix;     // in there, it is a cube of size 1 around the origin
            Vector3 scale = cube.localScale;
            var bounds = new Bounds(Vector3.zero, new Vector3(
                1 + 2 * margin / scale.x, 1 + 2 * margin / scale.y, 1 + 2 * margin / scale.z));
            var localRay = new Ray(toCube.MultiplyPoint3x4(ray.origin), toCube.MultiplyVector(ray.direction));
            if (!bounds.IntersectRay(localRay, out float localDistance)) return null;
            Vector3 hit = cube.localToWorldMatrix.MultiplyPoint3x4(localRay.GetPoint(localDistance));
            return Vector3.Dot(hit - ray.origin, ray.direction);
        }
    }
}
