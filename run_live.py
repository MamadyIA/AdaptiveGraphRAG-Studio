"""Start only the low-memory live interface. Stop the other Studio processes first."""
import uvicorn
if __name__=='__main__':
    uvicorn.run('live_app.server:app',host='127.0.0.1',port=8003,reload=False)
