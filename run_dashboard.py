"""Replace the old phase-1 process on port 8000; evaluator stays on 8001."""
import uvicorn
if __name__=='__main__':
    uvicorn.run('dashboard_app.server:app',host='127.0.0.1',port=8000,reload=False)
