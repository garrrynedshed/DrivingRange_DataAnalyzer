// The lawn of range_studio/course.py landscape(), worked out for each pixel so its edges stay sharp at any distance.
// Shapes are in yards and blended over the width of a pixel, so nothing shimmers far off.
Shader "ShotViewer/Ground"
{
    Properties { [NoScaleOffset] _Grass ("Grass", 2D) = "gray" {} }
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" "RenderType" = "Opaque" "Queue" = "Geometry+10" }
        Pass
        {
            Tags { "LightMode" = "UniversalForward" }
            HLSLPROGRAM
            #pragma vertex Vertex
            #pragma fragment Fragment
            #pragma multi_compile_instancing
            #include "Scenery.hlsl"

            TEXTURE2D(_Grass);
            SAMPLER(sampler_Grass);

            struct Input { float3 position : POSITION; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct Varyings { float4 position : SV_POSITION; float2 ground : TEXCOORD0; UNITY_VERTEX_OUTPUT_STEREO };

            Varyings Vertex(Input input)
            {
                Varyings output;
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(output);
                float3 world = input.position;
                world.xz += _Viewpoint.xz;  // the mesh is a disc around the player
                output.position = TransformWorldToHClip(world);
                output.ground = world.xz;
                return output;
            }

            // How much of the pixel lies where the value is above zero.
            float Cover(float value) { return saturate(value / max(fwidth(value), 1e-5) + 0.5); }

            // 1 where floor(at) is even and 0 where it is odd, averaged over the pixel.
            float Alternate(float at)
            {
                float width = max(fwidth(at), 1e-4);
                float2 ends = abs(frac((at + float2(-0.5, 0.5) * width) * 0.5) - 0.5);
                return 0.5 + (ends.x - ends.y) / width;
            }

            // A line at least a pixel wide.
            float Line(float distance, float halfWidth)
            {
                float pixel = max(fwidth(distance), 1e-5);
                return saturate((max(halfWidth, pixel * 0.5) - abs(distance)) / pixel + 0.5);
            }

            float Bunker(float2 at, float4 shape)
            {
                at -= shape.xy;
                float2 scaled = float2(at.x, at.y + 1.4 * sin(at.x * 0.33)) / shape.zw;
                return dot(scaled, scaled);
            }

            float4 Fragment(Varyings input) : SV_Target
            {
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(input);
                float2 at = input.ground.yx / 0.9144;  // x down range, y right of the target line, as in course.py
                float edge = 42 + 5 * sin(at.x * 0.035) - abs(at.y);

                float3 color = float3(48, 115, 63);
                color = lerp(color, float3(79, 139, 56), Cover(min(edge + 4, min(at.x + 17, 340 - at.x))));
                float fairway = Cover(min(edge, min(at.x + 14, 335 - at.x)));
                color = lerp(color, lerp(float3(128, 179, 70), float3(110, 164, 64), Alternate(at.x / 12)), fairway);
                // A pixel near the horizon is wider than the green and the sand, which would give it a share of them anywhere.
                float course = step(abs(at.y), 70) * step(abs(at.x - 160), 190);
                float2 green = (at - float2(258, -2)) / float2(23, 15);
                color = lerp(color, float3(155, 198, 95), Cover(1 - dot(green, green)) * course);

                // Target line and the two rings around each flag, under the sand as nothing crosses it.
                float dash = Line(at.y, 0.02) * Alternate(at.x / 4) * Cover(min(at.x, 312 - at.x));
                color = lerp(color, float3(193, 220, 145), dash);
                const float3 flags[4] = { float3(100, 13, 8), float3(155, -12, 9), float3(205, 14, 10), float3(258, -2, 11) };
                for (int i = 0; i < 4; i++)
                {
                    float away = length(at - flags[i].xy);
                    float small = saturate(flags[i].z / max(fwidth(away), 1e-5));  // fades before it is a smear
                    color = lerp(color, float3(214, 234, 186), Line(away - flags[i].z, 0.16) * small);
                    color = lerp(color, float3(225, 238, 193), Line(away - flags[i].z * 0.55, 0.1) * small);
                }

                const float4 bunkers[4] = { float4(239, 19, 12, 6), float4(274, -20, 10, 7), float4(143, -37, 17, 6), float4(88, 41, 14, 5) };
                for (int j = 0; j < 4; j++)
                {
                    float inside = Bunker(at, bunkers[j]);
                    color = lerp(color, float3(83, 125, 57), Cover(1.15 - inside) * course);
                    color = lerp(color, float3(234, 219, 165), Cover(1 - inside) * course);
                }

                // Blades near the feet. The mipmaps fade to plain grey, so the lawn is smooth further off.
                float blades = SAMPLE_TEXTURE2D(_Grass, sampler_Grass, input.ground * 1.9).r
                    + SAMPLE_TEXTURE2D(_Grass, sampler_Grass, input.ground.yx * 0.23).r - 1;
                color *= 1 + blades * 0.45;

                float mist = clamp((distance(input.ground, _Viewpoint.xz) / max(_Viewpoint.w, 1) - 1) / 3, -0.32, HAZE);
                color += (MIST_COLOR - color) * mist;
                return float4(SRGBToLinear(saturate(color / 255)), 1);
            }
            ENDHLSL
        }
    }
}
