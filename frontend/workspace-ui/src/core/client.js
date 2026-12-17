// The workspace request supplies the authenticated session, handles expiry and
// applies the role's write rules. JSON is sent by the shared Axios transport.
export function createClient(request){
  return {
    get(path){return request(path,{method:'GET'})},
    post(path,body){return request(path,{method:'POST',body})}
  }
}
