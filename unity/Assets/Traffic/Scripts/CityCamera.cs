using UnityEngine;
using UnityEngine.InputSystem;

namespace Traffic
{
    /// <summary>
    /// Three ways to look at the city:
    ///   Overview  looks at a point on the ground. Drag the ground with the left button to move, with the right button to
    ///             turn, wheel to zoom towards the mouse. Arrows or ZQSD also move, A and E also turn.
    ///   Free      flies anywhere. ZQSD to move, A and E to go down and up, right button to look, Shift to go faster.
    ///   Follow    stays behind a vehicle. Wheel to get closer, drag with the left button to leave it.
    /// Keys are read by position: they are written here for AZERTY, and are WASD, Q and E on QWERTY.
    /// </summary>
    public class CityCamera : MonoBehaviour
    {
        public enum View { Overview, Free, Follow }

        public Vector3 target;
        public float distance = 1500, yaw, pitch = 50;

        /// <summary>Pixels: below this, a pressed mouse is a click and not a drag.</summary>
        public const float DragStart = 6;

        Vector2 pressedAt;
        bool pressed;
        Vector3 held;               // point of the ground under the mouse when the drag started
        float limit = 5000;         // metres from the centre: the city cannot be lost
        float followDistance = 18;
        Vector3 vehicle;
        float vehicleAngle;

        public View Mode { get; private set; }
        public string FollowedVehicle { get; private set; }
        /// <summary>True from the start of a drag until the button is released, included.</summary>
        public bool IsDragging { get; private set; }
        /// <summary>The mouse is over a panel: it does not move the camera.</summary>
        public bool MouseOnPanel { get; set; }

        /// <summary>How far the ground is, roughly: used to enlarge what would be too small to see.</summary>
        public float ViewDistance => Mode == View.Overview ? distance : Mode == View.Free ? transform.position.y : 0;

        public void Frame(Vector2 citySize)
        {
            Mode = View.Overview;
            FollowedVehicle = null;
            target = Vector3.zero;
            yaw = 0;
            pitch = 50;
            distance = Mathf.Max(citySize.x, citySize.y) * 0.6f;
            limit = Mathf.Max(citySize.x, citySize.y) * 0.75f;
        }

        /// <summary>Overview of one place, seen from close by.</summary>
        public void LookAt(Vector3 place, float fromDistance, float fromYaw, float fromPitch)
        {
            Mode = View.Overview;
            FollowedVehicle = null;
            target = place;
            distance = fromDistance;
            yaw = fromYaw;
            pitch = fromPitch;
        }

        public void ShowOverview()
        {
            if (Mode == View.Overview) return;
            // look at the place that was on screen
            Vector3 position = transform.position;
            if (Mode == View.Follow) target = vehicle;
            else
            {
                Vector3 forward = transform.forward;
                float reach = forward.y < -0.1f ? Mathf.Min(position.y / -forward.y, 1000) : 200;
                target = position + forward * reach;
            }
            target.y = 0;
            distance = Mathf.Max(300, position.y / Mathf.Sin(50 * Mathf.Deg2Rad));
            pitch = 50;
            Mode = View.Overview;
            FollowedVehicle = null;
        }

        public void ToggleFree()
        {
            if (Mode == View.Free)
            {
                ShowOverview();
                return;
            }
            Vector3 angles = transform.eulerAngles;
            yaw = angles.y;
            pitch = Mathf.DeltaAngle(0, angles.x);
            Mode = View.Free;
            FollowedVehicle = null;
        }

        public void Follow(string vehicleId)
        {
            FollowedVehicle = vehicleId;
            Mode = View.Follow;
        }

        /// <summary>Called at each image with the displayed position of the followed vehicle.</summary>
        public void SetVehiclePose(Vector3 centre, float angle)
        {
            vehicle = centre;
            vehicleAngle = angle;
        }

        /// <summary>Point of the ground on a ray; near or above the horizon, the ray stops at maxReach.</summary>
        public static Vector3 GroundPoint(Ray ray, float maxReach)
        {
            float reach = ray.direction.y < -0.001f ? Mathf.Min(ray.origin.y / -ray.direction.y, maxReach) : maxReach;
            Vector3 point = ray.GetPoint(reach);
            point.y = 0;
            return point;
        }

        /// <summary>New target when the distance is multiplied by factor and this point must stay where it is on screen.</summary>
        public static Vector3 ZoomTarget(Vector3 target, Vector3 point, float factor) => point + (target - point) * factor;

        Vector3 GroundUnder(Vector2 mouse) => GroundPoint(GetComponent<Camera>().ScreenPointToRay(mouse), distance * 4);

        void ReadDrag(Mouse mouse)
        {
            Vector2 position = mouse.position.ReadValue();
            if (mouse.leftButton.wasPressedThisFrame)
            {
                pressed = !MouseOnPanel;
                pressedAt = position;
            }
            if (!mouse.leftButton.isPressed) pressed = IsDragging = false;
            if (pressed && !IsDragging && Mode != View.Free && (position - pressedAt).magnitude > DragStart)
            {
                IsDragging = true;
                if (Mode == View.Follow) LookAt(new Vector3(vehicle.x, 0, vehicle.z), 70, transform.eulerAngles.y, 30);
                else held = GroundUnder(position);
            }
            else if (IsDragging && Mode == View.Overview) target += held - GroundUnder(position);
        }

        void LateUpdate()
        {
            float time = Time.unscaledDeltaTime;
            float wheel = Mouse.current == null || MouseOnPanel ? 0 : Mathf.Clamp(Mouse.current.scroll.ReadValue().y, -3, 3);
            float zoom = Mathf.Pow(0.88f, wheel);
            var move = new Vector3(Axis(Key.D, Key.A) + Axis(Key.RightArrow, Key.LeftArrow), 0,
                                   Axis(Key.W, Key.S) + Axis(Key.UpArrow, Key.DownArrow));
            bool wasFollowing = Mode == View.Follow;
            if (Mouse.current != null) ReadDrag(Mouse.current);
            switch (Mode)
            {
                case View.Overview:
                    // faster when seen from far away
                    target += Quaternion.Euler(0, yaw, 0) * move * (distance * 0.8f * time);
                    yaw += Axis(Key.E, Key.Q) * 70 * time;
                    if (Mouse.current != null && Mouse.current.rightButton.isPressed && !MouseOnPanel)
                    {
                        Vector2 turn = Mouse.current.delta.ReadValue() * 0.2f;
                        yaw += turn.x;
                        pitch = Mathf.Clamp(pitch - turn.y, 8, 89);
                    }
                    if (wheel != 0)
                    {
                        float next = Mathf.Clamp(distance * zoom, 30, 4000);
                        target = ZoomTarget(target, GroundUnder(Mouse.current.position.ReadValue()), next / distance);
                        distance = next;
                    }
                    target = new Vector3(Mathf.Clamp(target.x, -limit, limit), target.y, Mathf.Clamp(target.z, -limit, limit));
                    Quaternion rotation = Quaternion.Euler(pitch, yaw, 0);
                    transform.SetPositionAndRotation(target - rotation * Vector3.forward * distance, rotation);
                    if (wasFollowing && Mouse.current != null) held = GroundUnder(Mouse.current.position.ReadValue());
                    break;

                case View.Free:
                    if (Mouse.current != null && Mouse.current.rightButton.isPressed)
                    {
                        Vector2 drag = Mouse.current.delta.ReadValue() * 0.15f;
                        yaw += drag.x;
                        pitch = Mathf.Clamp(pitch - drag.y, -80, 89);
                    }
                    transform.rotation = Quaternion.Euler(pitch, yaw, 0);
                    float speed = Mathf.Clamp(transform.position.y, 15, 500) * (IsPressed(Key.LeftShift) ? 4 : 1);
                    Vector3 position = transform.position + (transform.rotation * move + Vector3.up * Axis(Key.E, Key.Q)) * (speed * time);
                    position.y = Mathf.Clamp(position.y, 2, 3000);
                    transform.position = position;
                    break;

                case View.Follow:
                    followDistance = Mathf.Clamp(followDistance * zoom, 8, 120);
                    Quaternion heading = Quaternion.Euler(0, vehicleAngle, 0);
                    Vector3 wanted = vehicle + heading * new Vector3(0, 0.45f, -1) * followDistance;
                    // smooth, except when the vehicle is far away: go straight there
                    bool far = (wanted - transform.position).magnitude > 300;
                    float blend = far ? 1 : 1 - Mathf.Exp(-5 * time);
                    transform.position = Vector3.Lerp(transform.position, wanted, blend);
                    transform.rotation = Quaternion.LookRotation(vehicle + Vector3.up * 1.5f - transform.position);
                    break;
            }
        }

        static bool IsPressed(Key key) => Keyboard.current != null && Keyboard.current[key].isPressed;

        static float Axis(Key plus, Key minus) => (IsPressed(plus) ? 1 : 0) - (IsPressed(minus) ? 1 : 0);
    }
}
