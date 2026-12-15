using UnityEditor;
using UnityEngine;

// The see-through parts of trees.png have a pale glow. It would turn the edges of the trees white, most of all in the
// small copies used far away, so here each takes the colour of the solid leaves nearby instead.
public class TreeSprites : AssetPostprocessor
{
    const float Solid = 0.85f, Faint = 1e-9f;  // the Trees shader shows what is solid

    void OnPostprocessTexture(Texture2D texture)
    {
        if (assetPath != "Assets/Textures/trees.png") return;

        // Every smaller copy averages the one before it, counting the solid pixels only.
        var levels = new Color[texture.mipmapCount][];
        levels[0] = texture.GetPixels();
        var weights = new float[levels.Length][];
        weights[0] = System.Array.ConvertAll(levels[0], pixel => pixel.a >= Solid ? 1 : Faint);
        for (int level = 1; level < levels.Length; level++)
        {
            int width = Mathf.Max(1, texture.width >> level), height = Mathf.Max(1, texture.height >> level);
            int wide = Mathf.Max(1, texture.width >> (level - 1)), high = Mathf.Max(1, texture.height >> (level - 1));
            levels[level] = new Color[width * height];
            weights[level] = new float[width * height];
            for (int y = 0; y < height; y++)
                for (int x = 0; x < width; x++)
                {
                    Color color = Color.clear;
                    float alpha = 0, total = 0;
                    for (int i = 0; i < 4; i++)
                    {
                        int from = Mathf.Min(2 * y + i / 2, high - 1) * wide + Mathf.Min(2 * x + i % 2, wide - 1);
                        color += levels[level - 1][from] * weights[level - 1][from];
                        alpha += levels[level - 1][from].a / 4;
                        total += weights[level - 1][from];
                    }
                    color /= total;
                    color.a = alpha;
                    levels[level][y * width + x] = color;
                    weights[level][y * width + x] = total / 4;
                }
        }

        // Back up from the smallest, so that pixels without anything solid in them get the colour of their surroundings.
        for (int level = levels.Length - 2; level >= 0; level--)
        {
            int width = Mathf.Max(1, texture.width >> level), smaller = Mathf.Max(1, texture.width >> (level + 1));
            int rows = levels[level + 1].Length / smaller;
            Color From(int x, int y) => levels[level + 1][Mathf.Clamp(y, 0, rows - 1) * smaller + Mathf.Clamp(x, 0, smaller - 1)];
            for (int i = 0; i < levels[level].Length; i++)
            {
                if (weights[level][i] > 2 * Faint) continue;
                float x = (i % width + 0.5f) / 2 - 0.5f, y = (i / width + 0.5f) / 2 - 0.5f;
                int left = Mathf.FloorToInt(x), low = Mathf.FloorToInt(y);
                Color around = Color.Lerp(
                    Color.Lerp(From(left, low), From(left + 1, low), x - left),
                    Color.Lerp(From(left, low + 1), From(left + 1, low + 1), x - left), y - low);
                around.a = levels[level][i].a;
                levels[level][i] = around;
            }
        }
        for (int level = 0; level < levels.Length; level++) texture.SetPixels(levels[level], level);
    }
}
