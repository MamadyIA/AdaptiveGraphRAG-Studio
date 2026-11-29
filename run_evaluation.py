"""Start the isolated evaluator site on loopback only."""
import uvicorn
if __name__=='__main__':
    uvicorn.run('eval_app.server:app',host='127.0.0.1',port=8001,reload=False)
