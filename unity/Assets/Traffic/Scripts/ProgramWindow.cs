using System;
using System.Runtime.InteropServices;

namespace Traffic
{
    /// <summary>The window of the Windows program. It covers the whole screen without any title bar, so it needs its own button.</summary>
    public static class ProgramWindow
    {
#if UNITY_STANDALONE_WIN && !UNITY_EDITOR
        const int Minimised = 6;

        [DllImport("user32.dll")] static extern IntPtr GetActiveWindow();
        [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr window, int state);

        /// <summary>Back with a click in the taskbar. The simulation goes on: it runs in the Python server.</summary>
        public static void Minimise() => ShowWindow(GetActiveWindow(), Minimised);
#else
        public static void Minimise() { }       // the editor keeps its own window
#endif
    }
}
