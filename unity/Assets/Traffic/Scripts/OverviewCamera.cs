using UnityEngine;
using UnityEngine.InputSystem;

namespace Traffic
{
    /// <summary>
    /// Looks at a point on the ground. Arrows or ZQSD (WASD) to move, A and E (Q and E) to turn, wheel to zoom.
    /// Keys are read by position, so the same fingers work on AZERTY and QWERTY keyboards.
    /// </summary>
    public class OverviewCamera : MonoBehaviour
    {
        public Vector3 target;
        public float distance = 1500, yaw, pitch = 50;

        public void Frame(Vector2 citySize)
        {
            target = Vector3.zero;
            distance = Mathf.Max(citySize.x, citySize.y) * 0.6f;
        }

        void LateUpdate()
        {
            Keyboard keys = Keyboard.current;
            if (keys != null)
            {
                float Axis(Key plus, Key plusAlternative, Key minus, Key minusAlternative) =>
                    (keys[plus].isPressed || keys[plusAlternative].isPressed ? 1 : 0)
                    - (keys[minus].isPressed || keys[minusAlternative].isPressed ? 1 : 0);
                var move = new Vector3(Axis(Key.D, Key.RightArrow, Key.A, Key.LeftArrow), 0,
                                       Axis(Key.W, Key.UpArrow, Key.S, Key.DownArrow));
                // unscaled time, and faster when seen from far away
                target += Quaternion.Euler(0, yaw, 0) * move * (distance * 0.8f * Time.unscaledDeltaTime);
                yaw += Axis(Key.E, Key.E, Key.Q, Key.Q) * 70 * Time.unscaledDeltaTime;
            }
            if (Mouse.current != null)
                distance *= Mathf.Pow(0.88f, Mathf.Clamp(Mouse.current.scroll.ReadValue().y, -3, 3));
            distance = Mathf.Clamp(distance, 30, 4000);
            Quaternion rotation = Quaternion.Euler(pitch, yaw, 0);
            transform.SetPositionAndRotation(target - rotation * Vector3.forward * distance, rotation);
        }
    }
}
