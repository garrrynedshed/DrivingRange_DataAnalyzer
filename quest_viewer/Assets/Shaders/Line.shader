// For the line renderers of a shot: a core with darker edges, or dashes one texture repeat apart.
Shader "ShotViewer/Line"
{
    Properties
    {
        _Color ("Core", Color) = (1, 1, 1, 1)
        _EdgeColor ("Edge", Color) = (0, 0, 0, 1)
        _Core ("Core share of the width", Float) = 1
        _Dash ("Dash share of a repeat", Float) = 1
        [Enum(UnityEngine.Rendering.CompareFunction)] _ZTest ("Depth test", Float) = 4
    }
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" "RenderType" = "TransparentCutout" "Queue" = "AlphaTest" }
        Pass
        {
            Tags { "LightMode" = "UniversalForward" }
            Cull Off
            ZTest [_ZTest]
            AlphaToMask On
            ColorMask RGB
            HLSLPROGRAM
            #pragma vertex Vertex
            #pragma fragment Fragment
            #pragma multi_compile_instancing
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

            CBUFFER_START(UnityPerMaterial)
            half4 _Color, _EdgeColor;
            float _Core, _Dash;
            CBUFFER_END

            struct Input { float3 position : POSITION; float2 uv : TEXCOORD0; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct Varyings { float4 position : SV_POSITION; float2 uv : TEXCOORD0; UNITY_VERTEX_OUTPUT_STEREO };

            Varyings Vertex(Input input)
            {
                Varyings output;
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(output);
                output.position = TransformObjectToHClip(input.position);
                output.uv = input.uv;
                return output;
            }

            half4 Fragment(Varyings input) : SV_Target
            {
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(input);
                float edge = _Core - abs(input.uv.y * 2 - 1);
                half4 color = lerp(_EdgeColor, _Color, _Core < 1 ? saturate(edge / max(fwidth(edge), 1e-4) + 0.5) : 1);
                float dash = _Dash * 0.5 - abs(frac(input.uv.x) - 0.5);
                color.a = _Dash < 1 ? saturate(dash / max(fwidth(input.uv.x), 1e-4) + 0.5) : 1;
                clip(color.a - 0.01);
                return color;
            }
            ENDHLSL
        }
    }
}
