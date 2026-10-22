/* Compatibility page boot: uses the same shared analysis reader. */
(()=>{'use strict';
 const host=document.getElementById('reportWorkspace');if(!host||!window.IDOSReportWorkspace)return;
 const params=new URLSearchParams(location.search);
 window.IDOSReportWorkspace.mount(host,{code:params.get('code'),version:params.get('version'),businessVersion:params.get('business_version'),section:location.hash,onSelect(selection){const query=new URLSearchParams({code:selection.code,version:selection.version});if(selection.businessVersion)query.set('business_version',selection.businessVersion);history.replaceState(null,'','/reports?'+query+(selection.section?'#'+selection.section:''));}});
})();
