using System;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;

namespace Traffic.EditorTools
{
    /// <summary>Menu Traffic > Build Application: the 3D view as a Windows program, opened by start_demo.bat.</summary>
    public static class AppBuilder
    {
        const string Program = "Build/Traffic.exe";

        [MenuItem("Traffic/Build Application")]
        public static void Build()
        {
            // a normal window, so that the web page can stay next to it
            PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
            PlayerSettings.defaultScreenWidth = 1280;
            PlayerSettings.defaultScreenHeight = 720;
            PlayerSettings.resizableWindow = true;
            BuildReport report = BuildPipeline.BuildPlayer(new[] { SceneCreator.ScenePath }, Program, BuildTarget.StandaloneWindows64, BuildOptions.None);
            if (report.summary.result != BuildResult.Succeeded) throw new Exception("The application was not built: " + report.summary.result);
            Debug.Log("Application built: " + Program);
        }
    }
}
