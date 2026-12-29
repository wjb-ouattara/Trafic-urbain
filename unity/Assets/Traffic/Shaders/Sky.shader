// A photographed sky by day, a computed one at dusk and at night. DayNight sets the values.
Shader "Traffic/Sky"
{
    Properties
    {
        [NoScaleOffset] _Photo ("Photo (whole sphere)", 2D) = "black" {}
        _PhotoOffset ("Turn of the photo, 0 to 1", Float) = 0
        _PhotoExposure ("Exposure of the photo", Float) = 1.4
        _Day ("Day, 0 to 1", Range(0, 1)) = 1
        _Zenith ("Colour above", Color) = (0.1, 0.2, 0.4, 1)
        _Horizon ("Colour at the horizon", Color) = (0.6, 0.5, 0.4, 1)
        _Glow ("Glow around the sun", Color) = (0, 0, 0, 1)
        _SunDirection ("Direction of the sun", Vector) = (0, 1, 0, 0)
    }
    SubShader
    {
        Tags { "Queue" = "Background" "RenderType" = "Background" "PreviewType" = "Skybox" "RenderPipeline" = "UniversalPipeline" }
        Cull Off
        ZWrite Off

        Pass
        {
            HLSLPROGRAM
            #pragma vertex Vertex
            #pragma fragment Fragment
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

            TEXTURE2D(_Photo);
            SAMPLER(sampler_Photo);
            float4 _SunDirection;
            half4 _Zenith, _Horizon, _Glow;
            float _PhotoOffset, _PhotoExposure, _Day;

            struct Attributes { float4 position : POSITION; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct Varyings { float4 position : SV_POSITION; float3 direction : TEXCOORD0; UNITY_VERTEX_OUTPUT_STEREO };

            Varyings Vertex(Attributes input)
            {
                Varyings output;
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(output);
                output.position = TransformObjectToHClip(input.position.xyz);
                output.direction = input.position.xyz;
                return output;
            }

            half4 Fragment(Varyings input) : SV_Target
            {
                float3 direction = normalize(input.direction);
                float2 place = float2(frac(atan2(direction.x, direction.z) / TWO_PI + _PhotoOffset), 0.5 + asin(clamp(direction.y, -1, 1)) / PI);
                // the sun of the photo is thousands of times brighter than the sky: Unity's sun already lights the city
                half3 photo = min(SAMPLE_TEXTURE2D_LOD(_Photo, sampler_Photo, place, 0).rgb, 6) * _PhotoExposure;

                half height = saturate(direction.y);
                half3 computed = lerp(_Horizon.rgb, _Zenith.rgb, pow(height, 0.45));
                half towardsSun = saturate(dot(direction, _SunDirection.xyz));
                computed += _Glow.rgb * (pow(towardsSun, 5) * 0.3 + pow(towardsSun, 90)) * pow(1 - height, 2);
                return half4(lerp(computed, photo, _Day), 1);
            }
            ENDHLSL
        }
    }
}
