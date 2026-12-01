#if UNITY_EDITOR
using System.IO;
using UnityEditor;
using UnityEngine;

namespace MindThePaws.EditorTools
{
    /// <summary>
    /// Import automat pentru texturile „coapte” din Blender, puse lângă modele în Assets/Resources/MindThePaws/Models:
    ///  - *_normal.png  → Normal map (tangent space), liniar;
    ///  - *_mask.png    → liniar (R = metalic, A = netezime — ca _MetallicGlossMap din URP Lit), cu alpha păstrat;
    ///  - *_basecolor.png → sRGB, mipmaps.
    /// Jocul le aplică singur din cod (AutoAssetLoader.ApplyBakedTextures). Nu atinge scena și nici ProjectSettings.
    /// </summary>
    public class PropTextureImport : AssetPostprocessor
    {
        static string Kind(string path)
        {
            if (string.IsNullOrEmpty(path)) return null;
            path = path.Replace('\\', '/');
            if (!path.Contains("/Resources/MindThePaws/Models/")) return null;
            string file = Path.GetFileNameWithoutExtension(path).ToLowerInvariant();
            if (file.EndsWith("_normal")) return "normal";
            if (file.EndsWith("_mask")) return "mask";
            if (file.EndsWith("_basecolor")) return "basecolor";
            if (file.EndsWith("_sprite")) return "sprite";
            return null;
        }

        void OnPreprocessTexture()
        {
            string kind = Kind(assetPath);
            if (kind == null) return;
            var ti = assetImporter as TextureImporter;
            if (ti == null) return;
            ti.mipmapEnabled = true;
            ti.maxTextureSize = 2048;
            switch (kind)
            {
                case "normal":
                    ti.textureType = TextureImporterType.NormalMap;
                    ti.sRGBTexture = false;
                    break;
                case "mask":
                    ti.textureType = TextureImporterType.Default;
                    ti.sRGBTexture = false;
                    ti.alphaSource = TextureImporterAlphaSource.FromInput;
                    ti.alphaIsTransparency = false;
                    break;
                case "sprite":                                      // personaj 2D decupat (ex. fairy_lumi_sprite)
                    ti.textureType = TextureImporterType.Default;
                    ti.sRGBTexture = true;
                    ti.alphaSource = TextureImporterAlphaSource.FromInput;
                    ti.alphaIsTransparency = true;
                    ti.wrapMode = TextureWrapMode.Clamp;
                    ti.npotScale = TextureImporterNPOTScale.None;
                    ti.textureCompression = TextureImporterCompression.CompressedHQ;
                    break;
                default:
                    ti.textureType = TextureImporterType.Default;
                    ti.sRGBTexture = true;
                    break;
            }
        }
    }
}
#endif
