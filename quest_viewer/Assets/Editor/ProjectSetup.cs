using System.IO;
using System.Reflection;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEditor.XR.Management;
using UnityEditor.XR.Management.Metadata;
using UnityEditor.XR.OpenXR.Features;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.XR;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.XR.Management;
using UnityEngine.XR.OpenXR;
using UnityEngine.XR.OpenXR.Features;
using UnityEngine.XR.OpenXR.Features.Interactions;
using UnityEngine.XR.OpenXR.Features.MetaQuestSupport;

// Sets the project up and builds the headset app, from the Shot Viewer menu or with -batchmode -executeMethod.
// An exception ends a batch run with a non-zero exit code.
public static class ProjectSetup
{
    const string ScenePath = "Assets/Scenes/Range.unity";
    const string Apk = "Builds/ShotViewer.apk";

    // Safe to run again. It builds the scene anew each time, so change the scene here rather than by hand.
    [MenuItem("Shot Viewer/Configure")]
    public static void Configure()
    {
        if (!Application.isBatchMode && !EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
        ConfigurePlayer();
        ConfigureRendering();
        ConfigureXr();
        ImportTextResources();
        ImportPictures();
        BuildScene();
        AssetDatabase.SaveAssets();
        Debug.Log("Shot Viewer is configured.");
    }

    [MenuItem("Shot Viewer/Build for Quest")]
    public static void BuildQuest()
    {
        if (!File.Exists("Assets/Resources/shots.json"))
            throw new BuildFailedException("Assets/Resources/shots.json is missing. Run \"py quest_export.py\" in F:\\DrivingRange_Data first.");
        if (!File.Exists(ScenePath))
            throw new BuildFailedException("The scene is missing. Run Shot Viewer > Configure first.");
        if (EditorUserBuildSettings.activeBuildTarget != BuildTarget.Android)
        {
            // Unity cannot switch platform halfway through a batch run.
            if (Application.isBatchMode)
                throw new BuildFailedException("Add \"-buildTarget Android\" to the command line.");
            if (!EditorUserBuildSettings.SwitchActiveBuildTarget(BuildTargetGroup.Android, BuildTarget.Android))
                throw new BuildFailedException("Unity could not switch to Android. Is Android Build Support installed?");
            // The scripts first have to be compiled for Android, which Unity only does once this returns.
            Debug.Log("Unity is now set to Android. When it has finished compiling, choose Shot Viewer > Build for Quest again.");
            return;
        }

        Directory.CreateDirectory(Path.GetDirectoryName(Apk));
        EditorUserBuildSettings.buildAppBundle = false;
        BuildReport report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
        {
            scenes = new[] { ScenePath },
            locationPathName = Apk,
            targetGroup = BuildTargetGroup.Android,
            target = BuildTarget.Android
        });
        if (report.summary.result != BuildResult.Succeeded)
            throw new BuildFailedException($"The Quest build ended as {report.summary.result} with {report.summary.totalErrors} errors, listed above.");
        Debug.Log("Built " + Path.GetFullPath(Apk));
    }

    static void ConfigurePlayer()
    {
        PlayerSettings.companyName = "DrivingRange";
        PlayerSettings.productName = "Shot Viewer";
        PlayerSettings.colorSpace = ColorSpace.Linear;
        PlayerSettings.defaultInterfaceOrientation = UIOrientation.LandscapeLeft;  // the OpenXR package refuses to build for Quest otherwise
        PlayerSettings.SetApplicationIdentifier(NamedBuildTarget.Android, "com.drivingrange.shotviewer");
        PlayerSettings.SetScriptingBackend(NamedBuildTarget.Android, ScriptingImplementation.IL2CPP);
        PlayerSettings.SetUseDefaultGraphicsAPIs(BuildTarget.Android, false);
        PlayerSettings.SetGraphicsAPIs(BuildTarget.Android, new[] { GraphicsDeviceType.Vulkan });
        PlayerSettings.Android.targetArchitectures = AndroidArchitecture.ARM64;
        PlayerSettings.Android.minSdkVersion = AndroidSdkVersions.AndroidApiLevel32;
        PlayerSettings.Android.targetSdkVersion = AndroidSdkVersions.AndroidApiLevel34;  // what Meta asks of immersive apps
        PlayerSettings.Android.applicationEntry = AndroidApplicationEntry.GameActivity;
        PlayerSettings.Android.textureCompressionFormats = new[] { TextureCompressionFormat.ASTC };

        // There is no public setting for the input system: 1 is the new one. The editor has to restart to pick it up.
        var player = new SerializedObject(Unsupported.GetSerializedAssetInterfaceSingleton("PlayerSettings"));
        Find(player, "activeInputHandler").intValue = 1;
        player.ApplyModifiedPropertiesWithoutUndo();
    }

    static void ConfigureRendering()
    {
        const string path = "Assets/Settings/Quest.asset";
        var pipeline = AssetDatabase.LoadAssetAtPath<UniversalRenderPipelineAsset>(path);
        if (pipeline == null)
        {
            AddFolder("Settings");
            var renderer = ScriptableObject.CreateInstance<UniversalRendererData>();
            renderer.intermediateTextureMode = IntermediateTextureMode.Auto;  // an extra full-screen copy is slow on Quest
            AssetDatabase.CreateAsset(renderer, "Assets/Settings/QuestRenderer.asset");
            pipeline = UniversalRenderPipelineAsset.Create(renderer);
            AssetDatabase.CreateAsset(pipeline, path);
        }
        pipeline.msaaSampleCount = 4;
        pipeline.supportsHDR = false;
        pipeline.shadowDistance = 0;
        EditorUtility.SetDirty(pipeline);
        GraphicsSettings.defaultRenderPipeline = pipeline;
    }

    static void ConfigureXr()
    {
        const string path = "Assets/XR/XRGeneralSettingsPerBuildTarget.asset";
        if (!EditorBuildSettings.TryGetConfigObject(XRGeneralSettings.settingsKey, out XRGeneralSettingsPerBuildTarget xr))
        {
            xr = AssetDatabase.LoadAssetAtPath<XRGeneralSettingsPerBuildTarget>(path);
            if (xr == null)
            {
                AddFolder("XR");
                xr = ScriptableObject.CreateInstance<XRGeneralSettingsPerBuildTarget>();
                AssetDatabase.CreateAsset(xr, path);
            }
            EditorBuildSettings.AddConfigObject(XRGeneralSettings.settingsKey, xr, true);
        }

        foreach (var group in new[] { BuildTargetGroup.Standalone, BuildTargetGroup.Android })
        {
            if (!xr.HasManagerSettingsForBuildTarget(group)) xr.CreateDefaultManagerSettingsForBuildTarget(group);
            // On the PC Play mode has to work without a headset, so nothing starts there.
            xr.SettingsForBuildTarget(group).InitManagerOnStart = group == BuildTargetGroup.Android;
            EditorUtility.SetDirty(xr.SettingsForBuildTarget(group));
        }

        string loader = typeof(OpenXRLoader).FullName;
        XRPackageMetadataStore.AssignLoader(xr.ManagerSettingsForBuildTarget(BuildTargetGroup.Android), loader, BuildTargetGroup.Android);
        if (!XRPackageMetadataStore.IsLoaderAssigned(loader, BuildTargetGroup.Android))
            throw new BuildFailedException("The OpenXR loader could not be assigned for Android.");

        FeatureHelpers.RefreshFeatures(BuildTargetGroup.Android);
        OpenXRSettings openXr = OpenXRSettings.GetSettingsForBuildTargetGroup(BuildTargetGroup.Android);
        if (openXr == null) throw new BuildFailedException("There are no OpenXR settings for Android. Is Android Build Support installed?");
        openXr.renderMode = OpenXRSettings.RenderMode.SinglePassInstanced;  // multiview on Quest
        openXr.latencyOptimization = OpenXRSettings.LatencyOptimization.PrioritizeInputPolling;  // Meta's advice, against judder
        EditorUtility.SetDirty(openXr);
        Enable<OculusTouchControllerProfile>(openXr);
        TargetQuest3(Enable<MetaQuestFeature>(openXr));
    }

    static T Enable<T>(OpenXRSettings openXr) where T : OpenXRFeature
    {
        T feature = openXr.GetFeature<T>();
        if (feature == null) throw new BuildFailedException($"OpenXR has no {typeof(T).Name} for Android.");
        feature.enabled = true;
        EditorUtility.SetDirty(feature);
        return feature;
    }

    // The package keeps its device list internal. Quest 3 is called eureka in the Android manifest.
    static void TargetQuest3(MetaQuestFeature quest)
    {
        var settings = new SerializedObject(quest);
        SerializedProperty devices = Find(settings, "targetDevices");
        bool found = false;
        for (int i = 0; i < devices.arraySize; i++)
        {
            SerializedProperty device = devices.GetArrayElementAtIndex(i);
            bool quest3 = device.FindPropertyRelative("manifestName").stringValue == "eureka";
            device.FindPropertyRelative("enabled").boolValue = quest3;
            found |= quest3;
        }
        if (!found) throw new BuildFailedException("The OpenXR package no longer lists Quest 3 as a target device.");
        settings.ApplyModifiedPropertiesWithoutUndo();
    }

    static void ImportTextResources()
    {
        const string settings = "Assets/TextMesh Pro/Resources/TMP Settings.asset";
        if (File.Exists(settings)) return;

        // The public ImportPackage waits for the next editor tick, which a batch run never reaches.
        string package = Path.GetFullPath("Packages/com.unity.ugui/Package Resources/TMP Essential Resources.unitypackage");
        typeof(AssetDatabase).GetMethod("ImportPackageImmediately", BindingFlags.Static | BindingFlags.NonPublic)
            ?.Invoke(null, new object[] { package });
        AssetDatabase.Refresh();
        if (!File.Exists(settings))
            throw new BuildFailedException("The TextMesh Pro essentials were not imported. In Unity choose Window > TextMeshPro > Import TMP Essential Resources, then run Configure again.");
    }

    static void ImportPictures()
    {
        const string grass = "Assets/Textures/Grass.png";
        if (!File.Exists(grass))
        {
            File.WriteAllBytes(grass, MakeGrass().EncodeToPNG());
            AssetDatabase.ImportAsset(grass);
        }
        Import("valley", TextureWrapMode.Clamp, true);
        Import("trees", TextureWrapMode.Clamp, true);
        Import("Grass", TextureWrapMode.Repeat, false);  // plain numbers, not colours
    }

    static void Import(string name, TextureWrapMode wrap, bool color)
    {
        var importer = AssetImporter.GetAtPath($"Assets/Textures/{name}.png") as TextureImporter
            ?? throw new BuildFailedException($"Assets/Textures/{name}.png is missing.");
        importer.sRGBTexture = color;
        importer.npotScale = TextureImporterNPOTScale.None;
        importer.maxTextureSize = 4096;
        importer.mipmapEnabled = true;
        importer.filterMode = FilterMode.Trilinear;
        importer.anisoLevel = 8;
        importer.wrapMode = wrap;
        importer.SetPlatformTextureSettings(new TextureImporterPlatformSettings
        {
            name = "Android", overridden = true, maxTextureSize = 4096, format = TextureImporterFormat.ASTC_5x5
        });
        importer.SaveAndReimport();
    }

    // Grey with short lighter and darker blades, which run on over the edges so that it can be repeated.
    static Texture2D MakeGrass()
    {
        const int size = 256;
        var random = new System.Random(4);
        var shades = new float[size * size];
        for (int blade = 0; blade < 9000; blade++)
        {
            float x = random.Next(size), y = random.Next(size), lean = (float)random.NextDouble() - 0.5f;
            float shade = (float)random.NextDouble() - 0.5f;
            for (int i = random.Next(6, 16); i > 0; i--, x += lean, y++)
                shades[((int)y % size) * size + ((int)x + size) % size] = shade;
        }
        float average = 0;
        foreach (float shade in shades) average += shade / shades.Length;
        var grass = new Texture2D(size, size, TextureFormat.RGB24, false, true);
        grass.SetPixels(System.Array.ConvertAll(shades, shade => Color.white * (0.5f + 0.6f * (shade - average))));
        return grass;
    }

    static void BuildScene()
    {
        EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        RenderSettings.skybox = GetMaterial("Sky", "ShotViewer/Sky");
        RenderSettings.skybox.SetTexture("_Valley", GetPicture("valley"));

        var rig = new GameObject("Player").transform;
        var camera = new GameObject("Camera") { tag = "MainCamera" }.AddComponent<Camera>();
        camera.transform.SetParent(rig, false);
        camera.transform.localPosition = Vector3.up * 1.7f;  // eye height until a headset takes over
        camera.clearFlags = CameraClearFlags.Skybox;
        camera.fieldOfView = 70;  // wide enough to show the whole panel on a PC screen; a headset uses its own
        camera.nearClipPlane = 0.1f;
        camera.farClipPlane = 2000;
        var eye = camera.gameObject.AddComponent<TrackedPoseDriver>();
        eye.positionInput = Track("<XRHMD>/centerEyePosition", "Vector3");
        eye.rotationInput = Track("<XRHMD>/centerEyeRotation", "Quaternion");
        eye.trackingStateInput = Track("<XRHMD>/trackingState", "Integer");

        var viewer = new GameObject("Shot Viewer").AddComponent<ShotViewer>();
        viewer.rig = rig;
        viewer.eye = eye;
        viewer.near = GetMaterial("Near", "ShotViewer/Flat");

        // The windows are in front of the shot, so they come after it. Among each other depth sorts them.
        viewer.windows = viewer.gameObject.AddComponent<Windows>();
        viewer.windows.near = viewer.near;
        viewer.windows.pictures = GetMaterial("Pictures", "ShotViewer/Picture");
        viewer.windows.ray = GetMaterial("Ray", "ShotViewer/Line", "#C5F379");
        foreach (Material front in new[] { viewer.near, viewer.windows.pictures, viewer.windows.ray }) front.renderQueue = 2490;

        // The colours of range_studio/render.py.
        viewer.trail = AddLine("Trail", "#FFBD32", core: 0.6f, dash: 1);
        viewer.shadow = AddLine("Path on the ground", "#476A39", core: 1, dash: 0.6f);
        viewer.drop = AddLine("Drop line", "#FFFFFF", core: 1, dash: 0.45f);
        viewer.trail.positionCount = viewer.shadow.positionCount = 0;
        viewer.drop.enabled = false;

        viewer.flat = GetMaterial("Flat", "ShotViewer/Flat");
        viewer.club = GetMaterial("Club", "ShotViewer/Flat");
        viewer.dots = GetMaterial("Dots", "ShotViewer/Flat");
        viewer.tags = GetMaterial("Tags", "ShotViewer/Flat");
        // As in the Windows app nothing hides the shot: after the trees at 2450, each over the one before.
        Material[] shot = { viewer.drop.sharedMaterial, viewer.trail.sharedMaterial, viewer.club, viewer.dots, viewer.tags };
        for (int i = 0; i < shot.Length; i++)
        {
            shot[i].renderQueue = 2451 + i;
            // Except the club, whose own parts have to hide each other.
            shot[i].SetFloat("_ZTest", (float)(shot[i] == viewer.club ? CompareFunction.LessEqual : CompareFunction.Always));
        }
        viewer.ground = GetMaterial("Ground", "ShotViewer/Ground");
        viewer.ground.SetTexture("_Grass", GetPicture("Grass"));
        viewer.trees = GetMaterial("Trees", "ShotViewer/Trees");
        viewer.trees.SetTexture("_Sprites", GetPicture("trees"));

        AddFolder("Scenes");
        if (!EditorSceneManager.SaveScene(viewer.gameObject.scene, ScenePath))
            throw new BuildFailedException("Could not save " + ScenePath);
        EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };
    }

    static InputActionProperty Track(string binding, string type) =>
        new InputActionProperty(new InputAction(binding: binding, expectedControlType: type));

    // The viewer sets its points and its width.
    static LineRenderer AddLine(string name, string color, float core, float dash)
    {
        var line = new GameObject(name).AddComponent<LineRenderer>();
        line.sharedMaterial = GetMaterial(name, "ShotViewer/Line", color);
        line.sharedMaterial.SetColor("_EdgeColor", FromHex("#63431E"));
        line.sharedMaterial.SetFloat("_Core", core);
        line.sharedMaterial.SetFloat("_Dash", dash);
        line.textureMode = LineTextureMode.Tile;
        line.shadowCastingMode = ShadowCastingMode.Off;
        return line;
    }

    // Material files that the scene points to, so the build keeps their shaders.
    static Material GetMaterial(string name, string shader, string color = null)
    {
        string path = $"Assets/Materials/{name}.mat";
        Shader found = Shader.Find(shader);
        if (found == null) throw new BuildFailedException($"The shader {shader} was not found.");
        var material = AssetDatabase.LoadAssetAtPath<Material>(path);
        if (material == null)
        {
            AddFolder("Materials");
            material = new Material(found);
            AssetDatabase.CreateAsset(material, path);
        }
        material.shader = found;
        if (color != null) material.color = FromHex(color);
        EditorUtility.SetDirty(material);
        return material;
    }

    static Color FromHex(string hex) =>
        ColorUtility.TryParseHtmlString(hex, out Color color) ? color : throw new BuildFailedException($"{hex} is no colour.");

    static Texture2D GetPicture(string name) => AssetDatabase.LoadAssetAtPath<Texture2D>($"Assets/Textures/{name}.png");

    static void AddFolder(string name)
    {
        if (!AssetDatabase.IsValidFolder("Assets/" + name)) AssetDatabase.CreateFolder("Assets", name);
    }

    static SerializedProperty Find(SerializedObject settings, string name) =>
        settings.FindProperty(name) ?? throw new BuildFailedException($"{settings.targetObject.GetType().Name} has no setting called {name}.");
}
