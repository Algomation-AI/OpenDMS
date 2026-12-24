"""Procesu gaita for the UI: runs that are queued or running, and those that ended recently."""
from typing import Optional

from fastapi import APIRouter, Depends

from opendms.middleware.auth import get_current_user
from opendms.uapf import runs

router = APIRouter(prefix="/api/procesi", tags=["Procesu gaita"])


@router.get("/gaita")
async def gaita(minuti: int = 60, dokuments: Optional[int] = None, user=Depends(get_current_user)):
    return {"gaita": await runs.recent(max(1, min(minuti, 24 * 60)), dokuments)}


@router.get("/dokuments/{doc_id}/izsekosana", summary="Lēmumu izsekošana: modeļa ievade, atbilde un saimnieka lēmumi")
async def decision_trace(doc_id: int, pilns: bool = False, user=Depends(get_current_user)):
    from opendms.uapf import trace
    return {"izsekosana": await trace.for_document(doc_id, full=pilns)}


@router.get("/dokuments/{doc_id}/atkludosana",
            summary="Atkļūdošana: salīdzinājums ar biroja atbildi, lēmumu tabulu noteikumi ar ievadēm, modeļa izsaukumi")
async def debug_view(doc_id: int, user=Depends(get_current_user)):
    from opendms.uapf import atkludosana
    return await atkludosana.for_document(doc_id)


@router.get("/dokuments/{doc_id}/stasts", summary="Automatizācijas stāsts: soļi hronoloģiski, ar iemesliem, citātiem un atsaucēm")
async def story_view(doc_id: int, user=Depends(get_current_user)):
    from opendms.uapf import stasts
    return await stasts.story(doc_id)


@router.get("/dokuments/{doc_id}/kapec", summary="Kāpēc? Mūsu pamatojums, biroja pamatojums un jautājums birojam katram lēmumam")
async def why_view(doc_id: int, user=Depends(get_current_user)):
    from opendms.uapf import kapec
    return await kapec.for_document(doc_id)
