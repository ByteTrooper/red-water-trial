(()=>{
  const dialog=document.querySelector('#system-map-dialog');
  const trigger=document.querySelector('#open-system-map');
  const preview=document.querySelector('.diagram');
  const zoom=document.querySelector('#map-zoom');
  const image=document.querySelector('#map-full');
  const value=document.querySelector('#map-zoom-value');
  zoom.max='400';
  // phones start zoomed so labels are legible
  const open=event=>{event?.preventDefault();const z=innerWidth<700?250:100;zoom.value=z;value.textContent=z+'%';image.style.width=z+'%';dialog.showModal();document.querySelector('#close-system-map').focus();};
  trigger.addEventListener('click',open);
  preview.addEventListener('click',open);
  document.querySelector('#close-system-map').addEventListener('click',()=>dialog.close());
  dialog.addEventListener('click',event=>{if(event.target===dialog)dialog.close()});
  zoom.addEventListener('input',()=>{value.textContent=zoom.value+'%';image.style.width=zoom.value+'%'});
})();
