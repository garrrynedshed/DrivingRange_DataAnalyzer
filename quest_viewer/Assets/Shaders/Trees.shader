// Every tree in one mesh. A tree is a square whose corners are placed here: upright and facing the player,
// and once more flat on the ground for its shadow.
Shader "ShotViewer/Trees"
{
    Properties { [NoScaleOffset] _Sprites ("Sprites", 2D) = "white" {} }
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" "RenderType" = "TransparentCutout" "Queue" = "AlphaTest" }
        ColorMask RGB
        Cull Off

        HLSLINCLUDE
        #pragma multi_compile_instancing
        #include "Scenery.hlsl"

        TEXTURE2D(_Sprites);
        SAMPLER(sampler_Sprites);

        struct Input
        {
            float3 foot : POSITION;
            float2 corner : TEXCOORD0;
            float2 sizeAndKind : TEXCOORD1;
            UNITY_VERTEX_INPUT_INSTANCE_ID
        };
        struct Varyings { float4 position : SV_POSITION; float2 uv : TEXCOORD0; UNITY_VERTEX_OUTPUT_STEREO };

        // Trees that would fill a large part of the view are left out, as in the Windows app.
        bool TooClose(Input input) { return distance(input.foot, _Viewpoint.xyz) < input.sizeAndKind.x * 3; }

        float2 Away(Input input) { return normalize(input.foot.xz - _Viewpoint.xz + float2(0, 1e-4)); }
        ENDHLSL

        Pass
        {
            Tags { "LightMode" = "UniversalForward" }
            AlphaToMask On
            HLSLPROGRAM
            #pragma vertex Vertex
            #pragma fragment Fragment

            Varyings Vertex(Input input)
            {
                Varyings output;
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(output);
                float size = TooClose(input) ? 0 : input.sizeAndKind.x;
                float2 away = Away(input);
                float3 world = input.foot;
                world.xz += float2(away.y, -away.x) * (input.corner.x - 0.5) * size;
                world.y += (input.corner.y - 0.04) * size;
                output.position = TransformWorldToHClip(world);
                output.uv = float2((input.sizeAndKind.y + input.corner.x) / 3, input.corner.y);
                return output;
            }

            float4 Fragment(Varyings input) : SV_Target
            {
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(input);
                float4 color = SAMPLE_TEXTURE2D(_Sprites, sampler_Sprites, input.uv);
                // Anything fainter is the pale glow around the leaves.
                color.a = saturate((color.a - 0.85) / max(fwidth(color.a), 1e-4) + 0.5);
                clip(color.a - 0.01);
                return color;
            }
            ENDHLSL
        }

        Pass
        {
            Tags { "LightMode" = "SRPDefaultUnlit" }
            Blend SrcAlpha OneMinusSrcAlpha
            ZWrite Off
            HLSLPROGRAM
            #pragma vertex Vertex
            #pragma fragment Fragment

            Varyings Vertex(Input input)
            {
                Varyings output;
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(output);
                float size = TooClose(input) ? 0 : input.sizeAndKind.x;
                float2 away = Away(input);
                float2 at = (input.corner - float2(0.3, 0.5)) * float2(0.75, 0.6) * size;  // to the right, away from the light on the sprites
                float3 world = input.foot;
                world.xz += float2(away.y, -away.x) * at.x + away * at.y;
                world.y = 0.04;
                output.position = TransformWorldToHClip(world);
                output.uv = input.corner * 2 - 1;
                return output;
            }

            float4 Fragment(Varyings input) : SV_Target
            {
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(input);
                return float4(SRGBToLinear(float3(22, 66, 42) / 255), 0.7 * smoothstep(1, 0.25, length(input.uv)));
            }
            ENDHLSL
        }
    }
}
