using UnityEditor;
using UnityEngine;

// Imports the graphs that quest_export.py writes, so that a new export needs no settings by hand.
public class GraphImporter : AssetPostprocessor
{
    const string Folder = "Assets/Resources/graphs/";

    void OnPreprocessTexture()
    {
        if (!assetPath.StartsWith(Folder)) return;
        var importer = (TextureImporter)assetImporter;
        importer.alphaSource = TextureImporterAlphaSource.None;
        importer.npotScale = TextureImporterNPOTScale.None;
        importer.wrapMode = TextureWrapMode.Clamp;
        importer.mipmapEnabled = true;
        importer.mipmapFilter = TextureImporterMipFilter.KaiserFilter;
        importer.mipMapBias = -0.5f;  // a window shows about two thirds of the pixels, and the small print has to stay sharp
        importer.filterMode = FilterMode.Trilinear;
        importer.anisoLevel = 8;
        importer.maxTextureSize = 2048;
        importer.SetPlatformTextureSettings(new TextureImporterPlatformSettings
        {
            name = "Android", overridden = true, maxTextureSize = 2048, format = TextureImporterFormat.RGBA32
        });
    }

    // Unity itself leaves a picture uncompressed when it has mipmaps and its sides are no powers of two: 11 MB instead of 1.3.
    void OnPostprocessTexture(Texture2D picture)
    {
        if (assetPath.StartsWith(Folder) && context.selectedBuildTarget == BuildTarget.Android)
            EditorUtility.CompressTexture(picture, TextureFormat.ASTC_6x6, TextureCompressionQuality.Best);
    }

    public override uint GetVersion() => 1;
}
