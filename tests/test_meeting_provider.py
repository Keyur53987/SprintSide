"""Exercise the installed SDK's real schema conversion without a paid network call."""
import json
from unittest.mock import Mock
import pytest
from google import genai
from google.genai import types
import llm
from google.genai.errors import ClientError
from pydantic import ValidationError


@pytest.mark.parametrize('status', [400, 403])
def test_planning_retries_only_bad_requests_and_validates_the_retry(monkeypatch, status):
    client = Mock()
    rejection = ClientError(status, {'error': {'message': 'request rejected'}})
    client.models.generate_content.side_effect = [rejection, Mock(text='{"requirements": []}')]
    monkeypatch.setattr(llm, '_get_client', lambda: client)

    with pytest.raises(ValidationError if status == 400 else ClientError):
        llm.generate_delivery_stage('requirements', 'Track invoices', {}, {})

    assert client.models.generate_content.call_count == (2 if status == 400 else 1)
    if status == 400:
        retry_config = client.models.generate_content.call_args.kwargs['config']
        assert retry_config.response_json_schema is None
        assert 'JSON Schema' in retry_config.system_instruction
    client.close.assert_called_once()


def test_meeting_schema_serializes_through_google_sdk(monkeypatch):
    client = genai.Client(api_key="test-only-not-a-real-key")
    captured = []
    def fake_request(method, path, request_dict, *args, **kwargs):
        assert not {'temperature','topP','topK','candidateCount'} & request_dict['generationConfig'].keys(), 'Current Gemini models reject deprecated sampling parameters'
        captured.append(request_dict)
        output = {"tasks": [{"description": "Update guide", "owner": "Aman", "due_date": "Friday", "priority": "Medium", "source_quote": "Aman will update the guide by Friday."}]}
        return types.HttpResponse(headers={}, body=json.dumps({"candidates": [{"content": {"role": "model", "parts": [{"text": json.dumps(output)}]}, "finishReason": "STOP"}]}))
    monkeypatch.setattr(client._api_client, "request", fake_request)
    monkeypatch.setattr(llm, "_get_client", lambda: client)
    result = llm.extract_meeting_proposals.__wrapped__("Aman will update the guide by Friday.", "2026-11-04", "Asia/Kolkata")
    assert result[0]["source_quote"] == "Aman will update the guide by Friday."
    assert captured[0]["generationConfig"]["responseMimeType"] == "application/json"
    config = captured[0]["generationConfig"]
    assert "responseSchema" not in config
    assert config["responseJsonSchema"]["$defs"]["MeetingTaskExtract"]["properties"]["source_quote"]


def test_delivery_stages_use_real_sdk_schema_serialization(monkeypatch):
    from delivery_schema import RequirementsOutput
    client=genai.Client(api_key='test-only-not-a-real-key')
    captured=[]
    def fake_request(method,path,request_dict,*args,**kwargs):
        assert not {'temperature','topP','topK','candidateCount'} & request_dict['generationConfig'].keys(), 'Current Gemini models reject deprecated sampling parameters'
        captured.append(request_dict)
        output={'requirements':[{'key':'R1','title':'Tracking','outcome':'Track orders','acceptance':'Own orders only','basis':'Explicit','source_quote':'Track orders'}],'questions':[],'assumptions':[]}
        return types.HttpResponse(headers={},body=json.dumps({'candidates':[{'content':{'role':'model','parts':[{'text':json.dumps(output)}]},'finishReason':'STOP'}]}))
    monkeypatch.setattr(client._api_client,'request',fake_request)
    monkeypatch.setattr(llm,'_get_client',lambda:client)
    result=llm.generate_delivery_stage('requirements','Track orders',{}, {})
    assert result['requirements'][0]['key']=='R1'
    config = captured[0]['generationConfig']
    assert 'responseSchema' not in config
    assert config['responseJsonSchema']['$defs']['PlanRequirement']['properties']['basis']


def test_summary_uses_current_gemini_request_contract(monkeypatch):
    client=genai.Client(api_key='test-only-not-a-real-key')
    def fake_request(method,path,request_dict,*args,**kwargs):
        assert not {'temperature','topP','topK','candidateCount'} & request_dict['generationConfig'].keys()
        return types.HttpResponse(headers={},body=json.dumps({'candidates':[{'content':{'role':'model','parts':[{'text':'No unfinished tasks.'}]},'finishReason':'STOP'}]}))
    monkeypatch.setattr(client._api_client,'request',fake_request)
    monkeypatch.setattr(llm,'_get_client',lambda:client)
    assert llm.summarize_project_status([{'description':'Example','status':'Done','owner':'','due_date':'','priority':'Low'}]) == 'No unfinished tasks.'
