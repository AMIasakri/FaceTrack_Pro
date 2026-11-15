"""
Test InsightFace setup and GPU availability.
"""

import sys

import cv2
import numpy as np


def test_gpu():
    """Check if GPU is available for onnxruntime."""
    try:
        import onnxruntime as ort

        providers = ort.get_available_providers()
        print(f"ONNX Runtime version: {ort.__version__}")
        print(f"Available providers: {providers}")

        if "CUDAExecutionProvider" in providers:
            print("✅ GPU (CUDA) is available!")
            return True
        else:
            print("⚠️  GPU (CUDA) not available, using CPU")
            return False
    except ImportError as e:
        print(f"❌ onnxruntime not installed: {e}")
        return False


def test_insightface():
    """Test InsightFace model loading and face detection."""
    try:
        import insightface
        from insightface.app import FaceAnalysis

        print(f"\nInsightFace version: {insightface.__version__}")

        # Initialize FaceAnalysis (buffalo_sc is lightweight, ~300MB)
        print("\nLoading FaceAnalysis model (buffalo_sc)...")
        app = FaceAnalysis(
            name="buffalo_sc",
            providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
        )
        app.prepare(ctx_id=0, det_size=(640, 640))
        print("✅ Model loaded successfully!")

        # Create a dummy image (black image) to test detection
        print("\nTesting face detection on dummy image...")
        dummy_image = np.zeros((640, 640, 3), dtype=np.uint8)
        faces = app.get(dummy_image)
        print(f"✅ Face detection works! Found {len(faces)} faces (expected 0)")

        return True
    except Exception as e:
        print(f"❌ InsightFace test failed: {e}")
        import traceback

        traceback.print_exc()
        return False


if __name__ == "__main__":
    print("=" * 60)
    print("FaceTrack Pro - InsightFace Setup Test")
    print("=" * 60)

    gpu_ok = test_gpu()
    face_ok = test_insightface()

    print("\n" + "=" * 60)
    if gpu_ok and face_ok:
        print("🎉 All tests passed! Ready to build face recognition.")
    elif face_ok:
        print("✅ InsightFace works (CPU mode). Ready to build.")
    else:
        print("❌ Setup incomplete. Check the errors above.")
        sys.exit(1)
    print("=" * 60)