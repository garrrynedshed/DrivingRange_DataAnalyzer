// valley.png all the way round: four copies of 90 degrees, every second one mirrored so that they join.
Shader "ShotViewer/Sky"
{
    Properties { [NoScaleOffset] _Valley ("Valley", 2D) = "gray" {} }
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" "RenderType" = "Background" "Queue" = "Background" "PreviewType" = "Skybox" }
        Pass
        {
            Cull Off
            ZWrite Off
            HLSLPROGRAM
            #pragma vertex Vertex
            #pragma fragment Fragment
            #pragma multi_compile_instancing
            #include "Scenery.hlsl"

            TEXTURE2D(_Valley);
            SAMPLER(sampler_Valley);
            float4 _Valley_TexelSize;

            struct Input { float3 position : POSITION; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct Varyings { float4 position : SV_POSITION; float3 direction : TEXCOORD0; UNITY_VERTEX_OUTPUT_STEREO };

            Varyings Vertex(Input input)
            {
                Varyings output;
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(output);
                output.position = TransformObjectToHClip(input.position);
                output.direction = input.position;
                return output;
            }

            float4 Fragment(Varyings input) : SV_Target
            {
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(input);
                float3 direction = normalize(input.direction);

                // Turned 101 degrees so that the joins, above all the one with the low sun, are away from the middle of the views.
                float copies = atan2(direction.x, direction.z) / HALF_PI + 101.0 / 90 + 0.5;
                float across = 1 - abs(frac(copies * 0.5) * 2 - 1);
                float rise = direction.y / max(length(direction.xz), 1e-4);

                // The ground line of the picture is its row 677. Equal scale both ways keeps the hills in shape.
                float row = 677 - max(rise, 0) * _Valley_TexelSize.z / HALF_PI;
                float2 uv = float2(across, 1 - max(row, 0.5) * _Valley_TexelSize.y);
                float3 color = SAMPLE_TEXTURE2D(_Valley, sampler_Valley, uv).rgb;

                // Above the picture its blurred top edge goes on and turns into one blue overhead.
                float3 above = SAMPLE_TEXTURE2D_LOD(_Valley, sampler_Valley, float2(across, 1 - 32 * _Valley_TexelSize.y), 6).rgb;
                color = lerp(above, color, smoothstep(0, 120, row));
                color = lerp(color, SRGBToLinear(float3(22, 138, 232) / 255), smoothstep(0.35, 0.95, direction.y));

                // Below the horizon only a sliver shows past the edge of the lawn.
                float3 lawn = SRGBToLinear(lerp(float3(48, 115, 63), MIST_COLOR, HAZE) / 255);
                color = lerp(lawn, color, saturate(rise / max(fwidth(rise), 1e-6) + 0.5));
                return float4(color, 1);
            }
            ENDHLSL
        }
    }
}
