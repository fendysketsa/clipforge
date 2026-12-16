import importlib.util
import json
from pathlib import Path


GATEWAY_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-image-gateway.py"
SPEC = importlib.util.spec_from_file_location("local_image_gateway", GATEWAY_PATH)
assert SPEC and SPEC.loader
gateway = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gateway)


def _strengthened(prompt: str) -> dict[str, object]:
    payload = json.dumps({"prompt": prompt, "negative_prompt": "blurry"}).encode()
    return json.loads(gateway.GatewayHandler._strengthen_generation_request(payload))


def test_object_gateway_prompt_never_seeds_hands_or_people():
    result = _strengthened(
        "Visible moment: Tower crane lifts steel. VISIBLE OBJECT SCOPE: architecture and machinery."
    )

    positive = str(result["prompt"]).casefold()
    negative = str(result["negative_prompt"]).casefold()
    assert "hand" not in positive
    assert "person" not in positive
    assert "human" not in positive
    assert "hand" in negative
    assert "human" in negative


def test_people_gateway_prompt_demands_clean_portrait_detail():
    result = _strengthened("Visible moment: Seorang anak sedang makan bakso di warung.")

    positive = str(result["prompt"]).casefold()
    negative = str(result["negative_prompt"]).casefold()
    assert "strict portrait quality" in positive
    assert "clean readable face" in positive
    assert "melted face" in negative
    assert "tiny face" in negative


def test_gateway_health_probe_does_not_wake_the_model():
    handler = object.__new__(gateway.GatewayHandler)
    handler.path = "/clipforge/health"
    handler.wfile = __import__("io").BytesIO()
    handler.send_response = lambda code: None
    handler.send_header = lambda *args: None
    handler.end_headers = lambda: None
    handler._forward = lambda **kwargs: (_ for _ in ()).throw(AssertionError("wake"))
    handler.do_GET()
    assert b'"model": "on-demand"' in handler.wfile.getvalue()


def test_gateway_treats_reference_edits_as_generation_requests(monkeypatch):
    from contextlib import nullcontext
    handler = object.__new__(gateway.GatewayHandler)
    handler.path = "/v1/images/edits"
    forwarded = []
    monkeypatch.setattr(gateway, "release_ollama", lambda: None)
    monkeypatch.setattr(gateway, "generation_gpu", lambda **kwargs: nullcontext())
    handler._forward = lambda **kwargs: forwarded.append(kwargs)

    handler.do_POST()

    assert forwarded == [{"enhance_images": True, "strengthen_request": False}]


def test_film_framing_does_not_acquire_a_generic_large_portrait():
    result=_strengthened('FILM SHOT COMPOSITION: wide view. One boy sits in a classroom, original 3D style.')
    assert 'STRICT PORTRAIT QUALITY' not in result['prompt']
    assert 'SINGLE SCENE QUALITY' in result['prompt']
    assert 'floating head' in result['negative_prompt']


def test_native_controls_keep_composition_guards_without_changing_seed():
    controls=dict(prompt='FILM SHOT COMPOSITION: wide 3D classroom view.',seed=73,negative_prompt='blurry')
    result=_strengthened(controls['prompt']+' <sd_cpp_extra_args>'+json.dumps(controls)+'</sd_cpp_extra_args>')
    native=json.loads(result['prompt'].split('<sd_cpp_extra_args>')[1].split('</sd_cpp_extra_args>')[0])
    assert native['seed']==73
    assert 'SINGLE SCENE QUALITY' in native['prompt'] and 'medium composition' not in native['prompt']
    assert 'floating head' in native['negative_prompt']


def test_gpu_wait_timeout_returns_retryable_response(monkeypatch):
    from contextlib import contextmanager
    @contextmanager
    def busy(**kwargs):
        raise TimeoutError('GPU busy')
        yield
    handler=object.__new__(gateway.GatewayHandler)
    handler.path='/v1/images/generations'
    errors=[]
    handler._json_error=lambda status,message:errors.append((status,message))
    monkeypatch.setattr(gateway,'generation_gpu',busy)
    handler.do_POST()
    assert errors[0][0]==503 and 'GPU busy' in errors[0][1]


def test_unsupported_mask_edit_cannot_crash_native_generator(monkeypatch):
    import io
    body=(b'--boundary\r\nContent-Disposition: form-data; name="mask"; filename="mask.png"'
          b'\r\nContent-Type: image/png\r\n\r\nmask bytes\r\n--boundary--\r\n')
    handler=object.__new__(gateway.GatewayHandler)
    handler.path='/v1/images/edits'
    handler.headers={'Content-Length':str(len(body)),'Content-Type':'multipart/form-data; boundary=boundary'}
    handler.rfile=io.BytesIO(body)
    errors=[];handler._json_error=lambda status,message:errors.append((status,message))
    monkeypatch.setattr(gateway.http.client,'HTTPConnection',lambda *a,**k:(_ for _ in ()).throw(
        AssertionError('unsupported mask reached native generator')))
    handler._forward()
    assert errors[0][0]==422 and 'gambar asli tidak diubah' in errors[0][1]


def test_anime_upscaler_model_is_selectable(monkeypatch,tmp_path):
    import base64,io
    from PIL import Image
    buffer=io.BytesIO();Image.new('RGB',(64,64),'white').save(buffer,format='PNG')
    payload=json.dumps({'data':[{'b64_json':base64.b64encode(buffer.getvalue()).decode()}]}).encode()
    calls=[]
    def run(args,**kwargs):
        calls.append(args)
        Path(args[args.index('-o')+1]).write_bytes(b'upscaled')
        return type('Result',(),{'returncode':0,'stdout':'','stderr':''})()
    monkeypatch.setattr(gateway.subprocess,'run',run)
    monkeypatch.setattr(gateway.GatewayHandler,'_upscale_preserves_layout',staticmethod(lambda *a:(True,1.0)))
    monkeypatch.setattr(gateway.GatewayHandler,'upscaler_binary','/bin/true',raising=False)
    monkeypatch.setattr(gateway.GatewayHandler,'upscaler_model_dir',str(tmp_path),raising=False)
    gateway.GatewayHandler._enhance_generation_payload(payload,model='realesrgan-x4plus-anime')
    assert calls[0][calls[0].index('-n')+1]=='realesrgan-x4plus-anime'
